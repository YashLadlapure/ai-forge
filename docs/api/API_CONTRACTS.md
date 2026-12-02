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

### Planning & workspace (Phase 3)
`/projects/{pid}/requirements`, `/epics`, `/stories`, `/tasks` (+ `/tasks/{id}/subtasks`, `/comments`, `/dependencies`), `/sprints` (+ `/sprints/{id}/start|complete|items`), `/backlog` (rank), `/board`, `/milestones` — standard CRUD + list filters.
`/methodologies` (templates), `/projects/{pid}/workflow` (GET/PATCH), `/workflow/stages/{id}/transition` (POST), `/workflow/readiness` (GET), `/workflow/history`.
`/projects/{pid}/artifacts` (list/filter by type, phase, status), `/artifacts/{id}`, `/artifacts/{id}/versions`, `/artifacts/{id}/versions/{n}`, `/artifacts/{id}/diff?from=&to=`, `/artifacts/{id}/revisions` (POST create revision), `/artifacts/{id}/submit` (POST), `/artifacts/{id}/relationships`, `/artifacts/{id}/impact` (GET), `/projects/{pid}/documents` (upload multipart, list, download).

### Approvals (Phase 3 gates; full in Phase 4)
| GET | /approvals?status=&assigned_to=me&project= | Queue |
| GET | /approvals/{id} | Detail with original, proposed, diff, rationale, evidence, affected, provenance |
| POST | /approvals/{id}/approve | `{ "comments": "…" }` → applies transactionally; 409 if stale |
| POST | /approvals/{id}/edit-approve | `{ "edited_content": {…}, "comments": "…" }` |
| POST | /approvals/{id}/reject | `{ "comments": "…" }` required |
| POST | /approvals/{id}/request-revision | `{ "comments": "…" }` |

### AI (Phase 4+)
| GET | /agents | Registry (definitions, availability) |
| POST | /projects/{pid}/agents/{agent_key}/runs | `{ "task", "input_artifact_ids", "params", "model_hint" }` → 202 `{ job_id, run_id }` |
| GET | /projects/{pid}/agent-runs, /agent-runs/{id} | History, output, provenance, usage |
| GET | /models, /models/{id}/health; POST /models/{id}/check | Registered models and availability |
| PUT | /org/model-configurations/{id} | Provider/model config (admin) — no secrets in responses |
| POST | /evaluations, GET /evaluations/{id} | Model comparison runs (async) |
| GET | /jobs/{id} | Job status |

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
