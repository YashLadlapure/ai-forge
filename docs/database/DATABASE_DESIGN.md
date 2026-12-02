# AI-FORGE — Database Design

Status: Phase 1 design (logical schema). Actual tables and Alembic migrations arrive per phase; each phase creates only the tables it needs.

## 1. Conventions
- PostgreSQL 16 + `pgvector`. UUID primary keys (`uuid_generate_v4()`/`gen_random_uuid()`).
- Every tenant table: `organization_id uuid NOT NULL` (FK); project-scoped tables also `project_id uuid NOT NULL`.
- `created_at`, `updated_at timestamptz NOT NULL`; `created_by` where meaningful; soft delete (`deleted_at`) on user-facing entities; audit/activity/version tables are append-only.
- `row_version int` on mutable aggregates for optimistic concurrency.
- Enums as `text` + CHECK (easier migrations). Indexes on every FK and on (`organization_id`, `project_id`, status/created_at) query paths. Composite unique keys such as (`project_id`, `key`).
- Defense in depth: consider Postgres Row-Level Security on tenant tables in Phase 7 hardening.

## 2. ER diagram (core)

```mermaid
erDiagram
  organizations ||--o{ organization_members : has
  users ||--o{ organization_members : joins
  roles ||--o{ role_permissions : grants
  permissions ||--o{ role_permissions : in
  organizations ||--o{ projects : owns
  projects ||--o{ project_members : has
  users ||--o{ project_members : is
  methodologies ||--o{ workflow_definitions : seeds
  projects ||--|| workflow_definitions : uses
  workflow_definitions ||--o{ workflow_stages : has
  workflow_stages ||--o{ workflow_transitions : from
  projects ||--o{ requirements : has
  projects ||--o{ epics : has
  epics ||--o{ user_stories : groups
  user_stories ||--o{ tasks : splits
  tasks ||--o{ subtasks : splits
  projects ||--o{ sprints : plans
  projects ||--o{ artifacts : holds
  artifacts ||--o{ artifact_versions : versions
  artifacts ||--o{ artifact_relationships : links
  artifacts ||--o{ approval_requests : reviewed_by
  approval_requests ||--o{ approval_decisions : decided
  projects ||--o{ documents : stores
  documents ||--o{ document_chunks : chunked
  projects ||--o{ agent_runs : runs
  agent_runs ||--o{ agent_messages : logs
  agent_runs ||--o{ model_runs : calls
  model_registry ||--o{ model_configurations : configured
  projects ||--o{ test_plans : has
  test_plans ||--o{ test_cases : has
  test_cases ||--o{ test_executions : runs
  projects ||--o{ defects : tracks
  projects ||--o{ releases : ships
  releases ||--o{ deployments : deployed
  projects ||--o{ repository_links : links
  github_connections ||--o{ repository_links : provides
  ml_models ||--o{ ml_predictions : makes
  ml_models ||--o{ ml_evaluation_runs : evaluated
  ml_evaluation_runs ||--o{ evaluation_results : yields
```

## 3. Tables by domain

**Identity & org:** `organizations(id,name,slug,settings)`, `users(id,email unique,password_hash,display_name,is_active,mfa_secret_enc?,last_login_at)`, `organization_members(org_id,user_id,org_role)`, `roles(id,scope org|project,name)`, `permissions(id,code)`, `role_permissions(role_id,permission_id)`, `refresh_tokens(id,user_id,token_hash,family_id,expires_at,revoked_at)`, `password_reset_tokens`, `invitations`.

**Projects & workflow:** `projects(id,org_id,key,name,description,objectives,scope,status,health,methodology_id,start_date,target_date,row_version)`, `project_members(project_id,user_id,project_roles text[])`, `methodologies(id,key,name,template jsonb)`, `workflow_definitions(id,project_id,methodology_id,config jsonb,version)`, `workflow_stages`, `workflow_transitions`, `workflow_history(id,project_id,stage_id,from_status,to_status,actor,reason,at)`.

**Planning & requirements:** `requirements(id,project_id,artifact_id,type business|functional|non_functional,priority,status)`, `epics`, `user_stories(…,epic_id,requirement_id,acceptance_criteria)`, `tasks(…,story_id,assignee_id,estimate,status,sprint_id,rank)`, `subtasks`, `sprints(project_id,name,goal,start,end,status)`, `dependencies(source_type,source_id,target_type,target_id,kind)`, `comments(entity_type,entity_id,author,body)`, `milestones`.

> Requirements, epics, stories, designs, etc. exist as domain rows **and** are registered as `artifacts` so they share lifecycle, versioning, approval and traceability. The domain row holds query-friendly fields; the artifact version holds the full approved content snapshot.

**Artifacts:** `artifacts(id,org_id,project_id,type,phase,title,owner_id,status,current_version_id,row_version)`, `artifact_versions(id,artifact_id,number,content jsonb,content_hash,author_id,source human|agent,agent_run_id,status,created_at)` (immutable), `artifact_relationships(id,project_id,source_artifact_id,target_artifact_id,rel_type,confidence,created_by)`, `artifact_permissions(artifact_id,subject_type,subject_id,effect allow|deny,verbs)`, `documents(id,project_id,artifact_id,filename,mime,size,storage_key,sha256,status,uploaded_by)`, `document_chunks(id,org_id,project_id,document_id|artifact_id,version_id,chunk_index,text,embedding vector(N),source_ref jsonb,visibility)` with HNSW/ivfflat index and btree on (org_id,project_id).

**AI:** `agent_definitions(id,key,version,config)`, `agent_runs(id,org_id,project_id,agent_key,user_id,status,input jsonb,output jsonb,job_id,started_at,finished_at,error)`, `agent_messages(run_id,seq,role,content,redacted bool)`, `model_registry(id,provider,model_name,version,digest,status)`, `model_configurations(id,org_id,model_id,params jsonb,timeout_s,priority,fallback_to)`, `model_runs(id,agent_run_id,provider,model,version,prompt_version,tokens_in,tokens_out,latency_ms,cost_usd?,status,error)`, `jobs(id,type,status,progress,payload,result_ref,error,org_id,project_id,requested_by)`.

**Governance:** `approval_requests(id,org_id,project_id,artifact_id,base_version_id,proposed_version_id,agent_run_id,requested_by,reviewer_id,status,rationale,evidence jsonb,affected_artifact_ids,created_at,decided_at)`, `approval_decisions(id,request_id,reviewer_id,decision,edited_version_id?,comments,at)`, `audit_logs(id,org_id,actor_id,action,entity_type,entity_id,before jsonb,after jsonb,ip,request_id,at)` (append-only, revoke UPDATE/DELETE), `activity_logs(project_id,actor,verb,entity,summary,at)` (user-visible, no secrets), `notifications(id,user_id,type,entity_ref,title,body,read_at)`.

**Engineering:** `test_plans`, `test_cases(…,requirement_artifact_id,steps jsonb,expected)`, `test_executions(case_id,run_id,status,evidence,at)`, `defects(…,severity,status,found_in_release,linked_test_case)`, `security_findings(…,severity,status,source,remediation)`, `releases(project_id,version,status,notes_artifact_id)`, `deployments(release_id,environment,status,approved_by,deployed_at)`.

**Integrations:** `github_connections(org_id,installation_id,account,permissions,secret_ref)` (no raw tokens; encrypted refs), `repository_links(project_id,connection_id,repo_full_name,default_branch)`, `github_webhook_events(delivery_id unique,event,payload,received_at,processed_at)`, `task_git_links(task_id,branch|commit|pr_ref)`.

**ML:** `ml_models(id,key,version,task,artifact_uri,training_data_ref,status untrained|trained|retired,trained_at)`, `ml_predictions(model_id,entity_ref,features,prediction,confidence,at)`, `ml_evaluation_runs(model_id,dataset_ref,metrics_config,at)`, `evaluation_results(run_id,metric,value,sample_size)`.

## 4. Isolation and integrity rules
1. Repositories require `AuthContext`; query helpers always add `organization_id` (and `project_id`).
2. FKs include composite checks (e.g., artifact.project_id must equal parent project) through constraints/triggers where cheap, else service validation + tests.
3. `artifact_versions`, `audit_logs`, `workflow_history`, `approval_decisions` are immutable.
4. Vector rows are derived; deleting/superseding an artifact version updates `visibility`; retrieval filters by tenancy and status in SQL.
5. Secrets never stored in plaintext; encrypted with `AIFORGE_CREDENTIAL_ENCRYPTION_KEY` (rotatable).

## 5. Phase delivery of tables

| Phase | Tables |
|---|---|
| 2 | organizations, users, organization_members, roles/permissions, refresh/reset tokens, invitations, projects, project_members, audit_logs, activity_logs, notifications |
| 3 (built, migration 0002) | work_items (all item types), work_item_links, comments, sprints, milestones, workflow_stages, workflow_events, artifacts, artifact_versions, artifact_relationships, artifact_permissions, approval_requests; `projects.item_counter`. Methodology templates live in code. Not built: documents (uploads), jobs. |
| 4 (built, migration 0003) | model_configs, agent_runs, model_calls. Agent proposals reuse `artifacts` and `approval_requests`; no separate proposal table. |
| 5 | document_chunks, ML/model registry additions |
| 6 | test_*, defects, security_findings, ml_* |
| 7 | github_* , webhook events |
| 8 | releases, deployments, analytics views |

## Phase 5 additions (migration 0004)
- `rag_documents` (organization, project, artifact, version, content hash, embed model, indexed_at) unique per (artifact, version).
- `rag_chunks` (document, ordinal, heading, text, `embedding` vector(768); JSON on SQLite). Cosine search uses pgvector on PostgreSQL.
- `rag_evaluations` (project, k, approved_only, embed model, case count, recall_at_k, mrr, cases JSON).
- `model_versions` (organization, name, version, base model, license, status, training config, dataset card, eval metrics, artifact URI, notes).
- `agent_runs.use_memory`, `agent_runs.context_refs`. PostgreSQL gets the `vector` extension.

## Phase 6 additions (migration 0005)
- `work_items.completed_at` (nullable): set when an item enters the final column, cleared on reopen. Items completed before this column existed stay NULL.

## Phase 7 additions (migration 0006)
- `github_connections` (one per organization: account login, encrypted token, created by).
- `repository_links` (project, `repo_full_name`, default branch, encrypted webhook secret).
- `github_webhook_events` (unique `delivery_id`, event, repository, matched item count) for de-duplication.
- `git_links` (work item, repository link, kind branch|commit|pull_request, ref, title, url, state, head sha, CI state, source manual|webhook).
- `test_cases` (project, optional requirement, title, kind, preconditions, steps, expected, status, source, latest result), `test_executions` (case, result, notes, build ref, optional bug, executed by).
- `security_findings` (project, source secret_scan|dependency_scan, severity, title, location, detail without secrets, unique fingerprint per project, status, note).

## Phase 8 additions (migration 0007)
- `deployments` (project, environment development|staging|production, version, status succeeded|failed|rolled_back, git ref, notes, `deployed_at`, created by). Indexed on project and time.

