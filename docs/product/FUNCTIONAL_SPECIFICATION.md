# AI-FORGE — Functional Specification and Non-Functional Requirements

Status: Phase 1 draft. IDs (FR-xxx / NFR-xxx) are used for traceability into tests and later phases. "Phase" = implementation phase.

## A. Functional requirements

### A1. Identity and organization (Phase 2)
- FR-001 Register, log in, log out, recover password. Argon2id hashing; short-lived access + rotating refresh tokens.
- FR-002 First registrant creates an organization and becomes Org Admin; others join by invitation.
- FR-003 Org Admin manages members, roles, deactivation.
- FR-004 Optional MFA architecture (design hook only in Phase 2).
- FR-005 Every request is authorized server-side against org + project membership + permission.

### A2. Projects and dashboard (Phase 2)
- FR-010 Create project (name, key, description, objectives, scope, dates, methodology, team).
- FR-011 Project membership with a project role; PM manages members.
- FR-012 Project list: search, filter (status, health, methodology), sort, paginate.
- FR-013 Org dashboard (18 indicators, see PRD §4) restricted to authorized projects.
- FR-014 Project overview, objectives and scope editing (versioned as artifacts).
- FR-015 Notifications (in-app) and per-project activity history; audit log (admin-visible).

### A3. Project workspace (Phase 3)
- FR-020 Requirements (business/functional/non-functional) with priority, status, acceptance criteria.
- FR-021 Epics, user stories, tasks, subtasks, dependencies, assignments, comments.
- FR-022 Backlog with ranking; Kanban board with methodology-defined columns.
- FR-023 Sprint planning (create, assign items, start/complete); milestones.
- FR-024 Methodology templates (7) and per-project workflow configuration.
- FR-025 Workflow transitions with entry/exit criteria and approval gates; workflow history.
- FR-026 Artifact management: lifecycle, versioning, diff, relationships, comments, review history.
- FR-027 Shared workspace: document library, SDLC phase workspace, artifact viewer, readiness dashboard.
- FR-028 Phase handoff when prerequisites met (artifacts present, approvals complete, dependencies, entry criteria); notify owners.
- FR-029 Role-based + artifact-level permissions (see PERMISSIONS.md).

### A4. AI framework (Phase 4)
- FR-040 Provider interface + model router (select, timeout, retry, fallback, validation, usage/latency/token/cost tracking, provenance).
- FR-041 OpenAI integration (backend-only key) and Ollama integration (availability check, exact model tag).
- FR-042 Agent registry, orchestrator, async execution via background jobs, job-status endpoints, run history.
- FR-043 Agents 1–3 (Requirements, Planning, Architecture) producing structured, validated proposals.
- FR-044 Approval engine: approve / edit-and-approve / reject / request revision; stale-version check; transactional apply; audit; notify.
- FR-045 Agent permissions: agents act with the invoking user's authority, can only create proposals.

### A5. Custom LLM and RAG (Phase 5)
- FR-050 Dataset pipeline (license review, dedupe, PII scrub, splits), LoRA/QLoRA fine-tuning, evaluation vs base, model registry, inference service.
- FR-051 Document ingestion, extraction, chunking, embeddings, pgvector search, permission-filtered retrieval, source references, RAG evaluation.

### A6. Remaining agents, ML, impact (Phase 6)
- FR-060 Agents 4–9. FR-061 Effort, risk, defect models with honest "untrained" state. FR-062 Traceability graph (relational), impact reports, approval-controlled propagation. FR-063 Engineering intelligence dashboard.

### A7. Quality, security, GitHub (Phase 7)
- FR-070 Repository connection, branches/commits/PRs, task↔branch/commit links, CI status, signed webhooks. FR-071 Scanning and CI/CD pipelines.

### A8. Analytics, release (Phase 8)
- FR-080 Org/project/agent/model/ML/test/security analytics; model comparison dashboard; deployment monitoring; production Docker; backups; docs.

### A9. Cross-cutting UI behavior (every phase)
Search, filtering, sorting, pagination, validation, loading/empty/error states, confirmation dialogs, responsive, accessible, permission-aware controls. **Every control performs its action; every screen uses real backend data.**

## B. Non-functional requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-001 | Security | OWASP ASVS/Top 10 as verification basis; no certification claims without evidence |
| NFR-002 | Security | Argon2id; secrets only in env/managed secrets; stored third-party credentials encrypted |
| NFR-003 | Security | Rate limiting, request-size limits, restricted CORS, parameterized queries, safe errors, upload validation |
| NFR-004 | Isolation | All tenant tables carry organization_id (and project_id where applicable); every query scoped; cross-tenant tests mandatory |
| NFR-005 | Performance | Typical list/detail API p95 < 500 ms on dev hardware with seeded data; long AI/ML/ingestion work only in background jobs |
| NFR-006 | Scalability | Modular monolith; stateless API; workers scale horizontally; interfaces allow later extraction |
| NFR-007 | Reliability | Transactional state changes; idempotent job handlers; retries with backoff; graceful provider failure |
| NFR-008 | Availability | Health/readiness endpoints; app usable when AI providers are down |
| NFR-009 | Observability | Structured JSON logs with request/job IDs; no secrets/PII in logs; audit log append-only |
| NFR-010 | Data | Migrations (Alembic) for every schema change; soft delete where history matters; backups documented |
| NFR-011 | Usability | Responsive, WCAG 2.1 AA target, keyboard navigable, consistent design system |
| NFR-012 | Maintainability | Typed code, lint/type checks in CI, tests for business logic, docs updated with each change |
| NFR-013 | AI safety | Retrieved text treated as data; output schema validation; no shell/SQL tools for agents; sandbox for untrusted code |
| NFR-014 | Honesty | Metrics shown only if computed from real data; unavailable states displayed explicitly |
| NFR-015 | Portability | Runs locally via Docker Compose on Windows 11; cloud target decided in Phase 8 |
