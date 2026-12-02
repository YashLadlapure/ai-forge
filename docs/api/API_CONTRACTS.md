# AI-FORGE — API Contracts (v1)

Status: Phase 1 design contract. Endpoints are implemented per phase; FastAPI will generate OpenAPI which must match this document (contract tests in Phase 7).

## 1. Conventions
- Base path `/api/v1`. JSON. Auth: `Authorization: Bearer <access_token>`; refresh via httpOnly secure cookie on `/auth/refresh`.
- IDs: UUID. Timestamps: ISO-8601 UTC.
- List endpoints: `?page=1&page_size=25&sort=-created_at&q=...&<filters>` → `{ "items": [...], "page": 1, "page_size": 25, "total": 120 }`. Max page_size 100.
- Error shape (RFC 7807-style): `{ "error": { "code": "permission_denied", "message": "…", "details": {…}, "request_id": "…" } }`.
- Status codes: 200/201/202 (async job accepted → `{ "job_id" }`), 204, 400 validation (field details), 401, 403, 404 (also used to hide other tenants' resources), 409 conflict/stale version, 422, 429, 5xx (no internals).
- Mutations on versioned resources require `If-Match: <row_version>` (or `row_version` in body) → 409 on mismatch.
- Every resource response includes `capabilities` (e.g. `{ "can_edit": true, "can_approve": false }`) for UI; server re-checks on each call.
- Long-running work returns 202 + `job_id`; poll `GET /jobs/{job_id}`.
- Rate limits per IP and per user (429 + `Retry-After`).

## 2. Endpoint catalogue

### Auth & users (Phase 2)
| Method | Path | Purpose |
|---|---|---|
| POST | /auth/register | Create user + organization (first user) |
| POST | /auth/login | Email+password → access token, sets refresh cookie |
| POST | /auth/refresh | Rotate refresh token |
| POST | /auth/logout | Revoke refresh family |
| POST | /auth/forgot-password, /auth/reset-password | Recovery |
| GET/PATCH | /me | Profile |
| GET/POST | /org/members, /org/invitations | Manage members (admin) |
| PATCH/DELETE | /org/members/{user_id} | Role/deactivate |

### Projects (Phase 2–3)
| GET/POST | /projects | List (authorized only) / create |
| GET/PATCH/DELETE | /projects/{pid} | Detail / update (row_version) / archive |
| GET/POST/PATCH/DELETE | /projects/{pid}/members[/{uid}] | Membership |
| GET | /dashboard | Org dashboard aggregates |
| GET | /projects/{pid}/overview | Project overview aggregates |
| GET | /projects/{pid}/activity | Activity timeline |
| GET | /notifications; POST /notifications/{id}/read, /notifications/read-all | Notifications |
| GET | /org/audit-logs | Admin audit log |

### Planning & workspace (Phase 3, implemented)
Work items are one resource: requirements, epics, stories, tasks, subtasks and bugs share `/work-items` and are told apart by `type`. Parent rules: subtask under story/task/bug; story under epic; task/bug under epic or story; requirement and epic are top level.

| Method | Path | Notes |
|---|---|---|
| GET/POST | /projects/{pid}/work-items | Filters: type, status, assignee_id, sprint_id, parent_id, milestone_id, q, backlog, sort, page, page_size |
| GET/PATCH/DELETE | /projects/{pid}/work-items/{id} | PATCH needs `row_version` (409 `stale_version`); `clear: [field]` unsets optional fields |
| POST | /projects/{pid}/work-items/{id}/move | Reorder by rank (`before_id`/`after_id`) and/or change status |
| GET/POST/DELETE | /projects/{pid}/work-items/{id}/links[/{lid}] | `blocks`, `relates`, `duplicates`; cycles in `blocks` are rejected |
| GET/POST | /projects/{pid}/work-items/{id}/comments | |
| GET | /projects/{pid}/board?sprint_id= | Columns come from the methodology template |
| GET/POST/PATCH | /projects/{pid}/sprints[/{id}] | Plus POST `/start`, `/complete`, `/items`, `/items/remove` |
| GET/POST/PATCH | /projects/{pid}/milestones[/{id}] | |
| GET | /projects/{pid}/overview | Work, sprint, milestone, artifact and approval aggregates |

### Workflow and artifacts (Phase 3, implemented)
| Method | Path | Notes |
|---|---|---|
| GET | /projects/{pid}/workflow | Stages with readiness checklist and methodology columns |
| POST | /projects/{pid}/workflow/stages/{sid}/transition | `{ "action": "start|complete|reopen", "note" }`; 422 `not_ready` lists unmet criteria |
| GET | /projects/{pid}/workflow/history | Transition log |
| GET/POST | /projects/{pid}/artifacts | List filters: type, status, stage_key, q |
| GET/PATCH/DELETE | /projects/{pid}/artifacts/{id} | DELETE archives |
| POST | /projects/{pid}/artifacts/{id}/revisions | `{ base_version, content, change_note }`; 409 if `base_version` is stale |
| GET | /projects/{pid}/artifacts/{id}/versions[/{n}] | Immutable versions |
| GET | /projects/{pid}/artifacts/{id}/diff?from=&to= | Unified text diff |
| POST | /projects/{pid}/artifacts/{id}/submit | Requests approval of the current version |
| GET/POST/DELETE | /projects/{pid}/artifacts/{id}/relationships[/{rid}] | `derived_from`, `implements`, `verifies`, `relates` |
| GET/PUT | /projects/{pid}/artifacts/{id}/permissions | Owner and project managers only; PUT replaces the rule list |
| GET/POST | /projects/{pid}/artifacts/{id}/comments | |

### Approvals (Phase 3 gates implemented; agent proposals in Phase 4)
| Method | Path | Notes |
|---|---|---|
| GET | /approvals?status=&project_id= | Queue, limited to artifacts the caller can view |
| GET | /approvals/{id} | Detail |
| POST | /approvals/{id}/approve | `{ "comments" }` optional; 409 if the version is superseded |
| POST | /approvals/{id}/reject | `comments` required |
| POST | /approvals/{id}/request-revision | `comments` required |
| POST | /approvals/{id}/edit-approve | Phase 4, agent proposals only |

### AI (Phase 4, implemented)
| Method | Path | Notes |
|---|---|---|
| GET | /ai/providers | Provider availability (`openai`, `ollama`, `demo`); never returns keys |
| GET/POST | /ai/models | Registered models; POST is org admin only |
| PATCH/DELETE | /ai/models/{id} | Admin: label, temperature, enabled, default |
| GET | /projects/{pid}/agents | Registry with `can_run` for the caller |
| POST | /projects/{pid}/agents/{key}/runs | `{ task, input_artifact_ids, target_artifact_id?, feedback?, model_id?, stage_key?, title?, submit_for_approval }` → 202 run (status `queued`) |
| GET | /projects/{pid}/agent-runs[/{id}] | Requester and project managers only; detail includes validated output and per-call records |
| POST | /projects/{pid}/agent-runs/{id}/cancel | Queued or running runs |
| GET | /projects/{pid}/artifacts/{id}/provenance | Runs that produced versions of the artifact |

Run statuses: `queued`, `running`, `succeeded`, `failed`, `cancelled`. Clients poll the run.

### AI (later phases)
| GET | /models/{id}/health | Phase 5+ |
| POST | /evaluations, GET /evaluations/{id} | Model comparison runs (Phase 8) |

### RAG / ML (Phase 5–6)
`POST /projects/{pid}/rag/search` (permission-filtered, returns chunks + source refs), `POST /projects/{pid}/rag/ingest` (202 job), `GET /projects/{pid}/rag/status`; `POST /projects/{pid}/ml/predict/{effort|risk|defect}` (returns `{status: "model_not_trained"}` honestly), `GET /ml/models`, `POST /ml/models/{id}/evaluate`.

### Engineering & integrations (Phase 6–7)
`/projects/{pid}/test-plans|test-cases|test-executions|defects|security-findings|releases|deployments`; `/integrations/github/connect|repos`, `/projects/{pid}/repositories`, `/projects/{pid}/tasks/{id}/git-links`, `POST /webhooks/github` (signature verified, public, no JWT).

### Health
`GET /health/live`, `GET /health/ready` (db, redis, provider checks), unauthenticated, no sensitive detail.

## 3. Key payload contracts

**Login response**
```json
{ "access_token": "…", "token_type": "bearer", "expires_in": 900,
  "user": { "id": "uuid", "email": "…", "display_name": "…", "org": { "id": "uuid", "name": "…", "role": "org_admin" } } }
```

**Approval detail**
```json
{ "id": "uuid", "status": "PENDING", "artifact": { "id": "uuid", "type": "requirement", "title": "…" },
  "base_version": 3, "original": { }, "proposed": { }, "diff": [ { "path": "…", "old": "…", "new": "…" } ],
  "rationale": "…", "evidence": [ { "source": { "artifact_id": "uuid", "version": 3 }, "excerpt": "…" } ],
  "affected_artifacts": [ { "id": "uuid", "type": "test_case", "title": "…" } ],
  "agent": { "key": "requirements", "run_id": "uuid" },
  "model": { "provider": "openai", "name": "…", "version": "…", "prompt_version": "…" },
  "requested_by": "uuid", "reviewer": "uuid", "created_at": "…", "capabilities": { "can_approve": true } }
```

**Agent run request / result** — as defined in AGENT_ARCHITECTURE §2.

**Impact report**
```json
{ "trigger": { "artifact_id": "uuid", "from_version": 3, "to_version": 4 },
  "affected": [ { "artifact_id": "uuid", "type": "user_story", "phase": "requirements", "owner": "uuid", "relationship_path": ["derives_from"], "confidence": 0.8, "evidence": "…" } ],
  "proposals_requested": [ { "agent": "…", "run_id": "uuid" } ] }
```

## 4. Versioning and change policy
Breaking changes require `/api/v2`. Additive changes allowed in v1. Each phase's PR updates this file and the generated OpenAPI snapshot.

## Phase 5: project memory and model versions

All routes are under `/api/v1`. Errors use the standard shape.

| Method and path | Purpose | Who |
|---|---|---|
| `GET /projects/{pid}/rag/status` | Indexed documents, chunks, pending documents, embedding model | project member |
| `POST /projects/{pid}/rag/search` | `{query, k (1-20), approved_only}` → passages `{artifact_id, artifact_title, version, heading, text, score}` | project member; results limited to artifacts the caller can view |
| `POST /projects/{pid}/rag/reindex` | Rebuild the index | project manager |
| `POST` / `GET /projects/{pid}/rag/evaluations` | Run or list retrieval evaluations `{cases: [{question, expected_artifact_ids}], k, approved_only}` → `recall_at_k`, `mrr`, per-case detail | project manager |
| `POST /projects/{pid}/documents` | Multipart `file` (txt, md, pdf, docx; 5 MB), `type`, optional `title`, `stage_key` → draft artifact | contributor roles |
| `GET /ai/model-versions`, `POST /ai/model-versions` | List or register a fine-tuned model version | list: org member; register: org admin |
| `PATCH /ai/model-versions/{id}` | Change `status`, `eval_metrics`, `artifact_uri`, `notes`. `candidate` and `promoted` need `eval_metrics` (400 `evaluation_required`) | org admin |

Agent run requests accept `use_project_memory` (default true); run responses include `use_memory` and `context_refs`.

## Phase 6: engineering agents and intelligence

| Method and path | Purpose | Who |
|---|---|---|
| `POST /projects/{pid}/agents/{key}/runs` | New agent keys: `coding`, `testing`, `security`, `documentation`, `devops`, `monitoring` (same request and response as Phase 4) | roles listed per agent; project managers may run all |
| `GET /projects/{pid}/engineering/metrics` | Open and finished items, bugs, cycle time, sprint delivery, at-risk items (two or more warning signs), approval waits, agent usage, artifacts by status | project member; artifact figures and agent runs respect the caller's visibility |
| `GET /projects/{pid}/engineering/impact?entity=work_item\|artifact&id=` | What depends on the item, with relation, depth and a review flag | project member; hidden artifacts return 404 or are omitted |
| `GET /projects/{pid}/work-items/{id}/predictions` | `effort`, `defect` and `late` predictions with evidence: examples used, leave-one-out error versus baseline, nearest finished items, `reliable` and `available` flags | project member |

New artifact types: `code_proposal`, `security_report`, `documentation`, `devops_plan`, `health_report`.

## Phase 7: quality, security scans and GitHub
| Method and path | Purpose | Who |
|---|---|---|
| `GET/PUT/DELETE /integrations/github` | Status; save a read-only token (validated against GitHub); disconnect | PUT, DELETE: org admin |
| `GET /integrations/github/repos` | Repositories the token can read | org admin |
| `GET/POST /projects/{pid}/repositories`, `DELETE …/{id}` | Linked repositories. Create returns `webhook_secret` and `webhook_url` once | create and delete need project edit |
| `GET/POST /projects/{pid}/work-items/{id}/git-links`, `DELETE …/{link_id}` | Branch, commit or pull request links `{repository_id, kind, ref}` | add and remove need work edit |
| `POST /webhooks/github` | GitHub deliveries; HMAC `X-Hub-Signature-256`; every failure is 401 `invalid_signature` | public |
| `GET /projects/{pid}/quality/summary` | Coverage, results, pass rate, open bugs, failing CI links, security counts (only for security managers) | project member |
| `GET/POST /projects/{pid}/test-cases` (filters `status`, `result`, `requirement_id`), `PATCH …/{id}`, `POST …/import {run_id}` | Test cases; import from a succeeded Testing run (idempotent) | read: member; write: work edit |
| `GET/POST /projects/{pid}/test-cases/{id}/executions` | History; record `{result, notes, build_ref, create_bug}` | read: member; write: work edit |
| `GET /projects/{pid}/security/findings` (filters `status`, `severity`), `PATCH …/{id} {status, note}` | Findings and triage; accepted risk and false positive need a note | `SECURITY_MANAGE` |
| `POST /projects/{pid}/security/scans/secrets`, `POST …/dependencies {filename, content}` | Run a scan; returns `{scanned, new, reopened, existing, skipped, note}` | `SECURITY_MANAGE` |

## Phase 8: analytics and deployments
| Method and path | Purpose | Who |
|---|---|---|
| `GET /projects/{pid}/analytics` | Eight weekly buckets (work created and finished, tests passed and failed), totals, pass rate, agent usage with approval rate (90 days), open findings by severity (null without `SECURITY_MANAGE`), prediction readiness, 30-day delivery health | project member |
| `GET /org/analytics?days=` (7 to 365) | The same kinds of figures across the caller's own projects, plus project counts by status and health | any member |
| `GET /org/analytics/models?days=` | Per model: calls, error and invalid-output rates, average and p95 latency, tokens, approved and rejected drafts; fine-tuned versions with evaluation metrics; a caveat note | org admin |
| `GET /projects/{pid}/deployments?environment=&page=&page_size=` | Recorded deployments, newest first | project member |
| `POST /projects/{pid}/deployments` | Record `{environment, version, status, git_ref, notes, deployed_at?}`; environment `development|staging|production`, status `succeeded|failed|rolled_back` | `DEPLOY_RECORD` |
| `GET /projects/{pid}/deployments/summary?days=&environment=` | Frequency, change failure rate, mean time to restore, state of each environment | project member |

