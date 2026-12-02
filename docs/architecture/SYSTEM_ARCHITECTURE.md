# AI-FORGE — System Architecture

Status: Phase 1 design. Nothing here is implemented yet.

## 1. Principles
Modular monolith first; PostgreSQL is the source of truth; pgvector is only an index; frontend and backend separated; long-running work in background workers; clear module boundaries so parts can be extracted later. No microservices/MongoDB/graph DB until a concrete need exists.

## 2. Context and containers

```mermaid
flowchart LR
  U[Browser user] --> FE[Next.js frontend]
  FE -->|REST /api/v1 + JWT| API[FastAPI backend]
  API --> PG[(PostgreSQL + pgvector)]
  API --> RD[(Redis)]
  API -->|enqueue| W[Celery workers]
  W --> PG
  W --> RD
  W --> MR[Model Router]
  MR --> OAI[OpenAI API]
  MR --> OLL[Ollama runtime]
  MR --> CLLM[Custom SDLC LLM inference service]
  API --> OBJ[(Object storage: docs, model artifacts)]
  GH[GitHub] -->|signed webhooks| API
  API -->|GitHub App| GH
  TR[Model training pipeline - offline] --> CLLM
```

Containers (Docker Compose): `frontend`, `backend` (API), `worker`, `postgres` (pgvector image), `redis`, optional `ollama`, optional `llm-inference`, later `prometheus`/`grafana`.

## 3. Backend layering (FastAPI)

`api/` (routers, request/response schemas, dependencies) → `services/` (business rules, transactions) → `repositories/` (SQLAlchemy queries, always tenant-scoped) → `models/` (ORM). Cross-cutting in `core/` (config, security, logging, errors). Domain modules: `workflows/`, `agents/`, `orchestration/`, `rag/`, `ml/`, `integrations/`.

Rules: routers never touch the DB directly; services own transaction boundaries; every repository method takes an `AuthContext` (user, org, project, permissions) and filters by it; agents and workers call services, never repositories of other modules.

Backend modules (21): auth, users/orgs, projects, team/roles, methodology templates, workflow engine, requirements, epics/tasks, sprints, artifacts, versions, approvals, AI orchestration, agents, model router, RAG, ML, GitHub, analytics, notifications, audit.

## 4. Frontend architecture (Next.js App Router)

- Routes: `(auth)/login|register|forgot`, `(app)/dashboard|projects|team|my-tasks|approvals|agents|analytics|notifications|settings`, `(app)/projects/[projectId]/<section>`.
- `features/<domain>/` holds components, hooks, API calls and Zod schemas per domain; `components/ui` is the shared design system; `services/api.ts` is a typed fetch client with token refresh.
- TanStack Query for server state; React Hook Form + Zod for forms; Recharts for charts; React Flow for dependency/impact graphs; Tailwind + Lucide.
- Permission-aware UI: server returns `capabilities` per resource; UI hides/disables controls accordingly but **never** relies on UI for security.
- Every screen has loading/empty/error states.

## 5. Background jobs
Celery + Redis. A `jobs` record (id, type, status QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED, progress, result ref, error, org/project, requested_by) is created when work is enqueued; API returns `job_id`; clients poll `GET /api/v1/jobs/{id}` (SSE optional later). Handlers are idempotent; retries with exponential backoff; dead-letter on exhaustion. Used for: agent runs, ingestion/embedding, ML training/prediction, model evaluation, fine-tuning orchestration, impact analysis.

## 6. Artifact and versioning architecture
`artifacts` hold identity, type, phase, status, owner, `current_version_id`. Each change is an immutable `artifact_versions` row (content JSONB/text, number, author, source: human|agent, run id). Revisions of APPROVED artifacts are new versions in status PENDING; `current_version_id` moves only when an approval applies. `row_version` integer on artifacts gives optimistic concurrency.

## 7. Approval architecture
`approval_requests` reference artifact + base_version + proposed_version. On decision:
1. Verify reviewer has Approve permission on the artifact and is not the author.
2. Lock artifact row (`SELECT … FOR UPDATE`); compare `base_version` with `current_version_id`; if changed → mark `STALE`, require re-proposal.
3. Validate proposed content against type schema.
4. In **one transaction**: set new current version, supersede old, update relationships, write `approval_decisions`, `audit_logs`, `activity_logs`, `notifications`.
5. Post-commit: emit event for readiness/handoff evaluation.

## 8. Workflow and handoff
A project owns a `workflow_definition` (copied from a methodology template, customizable). The engine evaluates stage readiness on events (artifact approved, task done, gate passed). Handoff algorithm and conditions are in WORKFLOW_DESIGN.md. Handoff changes stage, notifies, exposes upstream artifacts, optionally enqueues configured agent runs that only create proposals.

## 9. Change Impact Intelligence
Relational: `artifact_relationships(source, target, type, confidence)` + `dependencies`. On approved-version publish, an impact job walks downstream edges (recursive CTE, depth-limited), builds an impact report (affected artifacts, phases, owners, evidence, confidence), notifies owners, and asks relevant agents for *proposals*. Nothing is auto-modified. See WORKFLOW_DESIGN.md §6.

## 10. Integrations
- **GitHub:** GitHub App (least privilege: read metadata, PRs, commits, checks; write only for authorized actions later). Webhook endpoint verifies `X-Hub-Signature-256` with constant-time compare; events stored in `github_webhook_events` (dedupe by delivery ID). No push/merge without human approval.
- **OpenAI/Ollama/custom LLM:** via Model Router only. API keys backend-only.

## 11. Observability
Structured JSON logs (request_id, user_id, org_id, job_id), `/health/live` and `/health/ready`, metrics endpoint for Prometheus (later), audit log separate from app logs.

## 12. Deployment topology
Local: Docker Compose. Production target (AWS/Azure) decided Phase 8; images built in CI, secrets from managed store, TLS terminated at ingress, DB backups with tested restore.

## 13. Key decisions log

| ID | Decision | Reason |
|---|---|---|
| ADR-001 | Modular monolith | One team, simpler ops, enforce boundaries in code |
| ADR-002 | Postgres + pgvector, no separate vector DB | Single transactional store; permission joins in SQL |
| ADR-003 | Celery + Redis | Mature, Windows-friendly via Docker; LangGraph runs *inside* tasks |
| ADR-004 | Argon2id + short JWT access + rotating refresh (httpOnly cookie) | Spec §15; limits token theft impact |
| ADR-005 | Relational traceability first | Spec §9; recursive CTEs sufficient initially |
| ADR-006 | Agents produce proposals only | Spec §6 human-in-the-loop |
| ADR-007 | SQLAlchemy 2.x + Alembic, UUID PKs | Spec §13 |
