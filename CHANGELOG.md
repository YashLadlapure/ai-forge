# Changelog

## [Unreleased] — Phase 8: Analytics, Deployment and Release
### Added
- Project and organization analytics: weekly work and test flow, agent usage with approval rate, open findings (for permitted roles), prediction readiness, delivery health.
- Model comparison for organization admins: calls, error and invalid-output rates, latency, tokens, approval rate, and fine-tuned versions with recorded evaluations.
- Deployment records (`DEPLOY_RECORD`), per-environment state, deployment frequency, change failure rate and time to restore; migration 0007.
- Analytics, Deployments and organization Analytics screens.
- Production images for the API and web app, `docker-compose.prod.yml` with a migration job, pinned backend dependencies, backup and restore scripts, `.env.production.example`, deployment guide.
- 5 new backend tests (115 total, SQLite and PostgreSQL).
### Not implemented or not verified
- No cost reporting, metrics endpoint, tracing, alerting, TLS configuration or high availability; deployments are recorded by people, not detected.
- No real model, dataset or training run has been used, so model quality and prediction accuracy are unmeasured.

## [Unreleased] — Phase 7: Quality, Security Scans and GitHub
### Added
- GitHub connection per organization with a read-only token stored encrypted; repository links with a one-time webhook secret; signed, idempotent webhook for pull requests, pushes and check runs; links to work items by key; manual links.
- Test cases, executions, optional bug creation, import from a Testing agent run, and a quality summary (coverage, results, pass rate, bugs, failing CI).
- Secret scan (artifacts and work items, never stores the value) and dependency scan (pasted manifest, osv.dev) with triage; `SECURITY_MANAGE` permission.
- Quality, Security and Code project screens, GitHub section in Settings, git links on work items.
- CI workflow and `backend/scripts/scan_repo.py`; migration 0006 (seven tables); 15 new backend tests (110 total, SQLite and PostgreSQL).
### Not implemented or not verified
- No live GitHub or osv.dev calls were made; the CI workflow has never run; nothing executes code or tests; no GitHub write actions or App authentication; the webhook is not rate limited.

## [Unreleased] — Phase 6: Engineering Agents and Intelligence
### Added
- Coding, Testing and QA, Security, Documentation, DevOps, and Monitoring agents on the existing run, approval and provenance path. Output is text; nothing is executed or applied.
- Engineering dashboard: open and finished work, bugs, cycle time, sprint delivery, items with two or more warning signs, approval waits, agent usage.
- Change-impact analysis for artifacts and work items, respecting artifact visibility.
- Effort, bug-risk and late-delivery predictions from similar finished items, each tested on the project's own history against a naive baseline and labelled unreliable when it does not beat it.
- `work_items.completed_at` (migration 0005); five new artifact types; the monitoring agent reads platform-computed metrics.
- 8 new backend tests (95 total, SQLite and PostgreSQL).
### Not implemented or not verified
- No trained ML models, no code execution sandbox, no real test runs, scans, GitHub or CI integration.
- Real-model output quality for the new agents and prediction accuracy on real projects are untested.

## [Unreleased] — Phase 5: Custom LLM, Fine-Tuning and RAG
### Added
- Project memory: heading-aware chunking, embeddings (offline hash, OpenAI, Ollama), pgvector cosine search, lazy indexing of current and approved artifact versions, access filtering inside the query.
- Document import (txt, md, pdf, docx) into draft artifacts; project memory screen with status, search, import and retrieval evaluation (recall@k, MRR).
- Agents can use approved project memory as context; sources are recorded on the run and shown on the run page.
- Custom provider for any OpenAI-compatible fine-tuned model; fine-tuned model version registry that requires evaluation metrics before promotion.
- `model-training/`: dataset validation, license allow-list, PII scrubbing, de-duplication, deterministic splits, dataset card, QLoRA training script, base-versus-tuned evaluation harness, model card template.
- Migration 0004; 17 backend tests (87 total, SQLite and PostgreSQL); 7 pipeline tests; frontend upload support in the API client.
### Not implemented or not verified
- No model has been trained or evaluated; the training script has not run on a GPU and there is no dataset.
- Embedding quality is unmeasured on real embeddings; the default hash embedder is lexical only.
- Indexing is synchronous (no Celery); uploaded files are not stored; scanned PDFs are not read.

## [Unreleased] — Phase 4: AI Agent Framework and Model Integrations
### Added
- Common provider interface with OpenAI, Ollama and an offline demo provider; central model router with retry, fallback and a per-call record (provider, model, tokens, latency, status).
- Organization model registry (admin-managed), provider availability endpoint, keys kept in backend settings only.
- Agent registry and background run execution with status, history, cancel and restart cleanup.
- Structured output validation with one corrective retry; invalid output fails the run instead of being repaired.
- Requirements Engineering, Planning and Estimation, and Architecture and Design agents. Output becomes a draft artifact submitted to the existing approval gate; reviewer comments feed re-runs.
- Per-agent role permissions, runs limited to the requester's own access, prompt-injection delimiters, model provenance on artifacts.
- Migration 0003, 26 new backend tests (70 total), AI Agents, run detail and AI model settings screens.
### Fixed
- CORS now allows PUT (artifact access rules could not be saved from the browser).
### Not implemented
- Celery/Redis workers (runs use an in-process worker thread), cost figures, creating work items from an approved plan, agents 4-9, RAG, custom model.

## Phase 3: Project Workspace and Adaptive SDLC
### Added
- Work items (requirements, epics, stories, tasks, subtasks, bugs) with hierarchy rules, priorities, assignees, story points, labels, due dates, links with dependency-cycle checks, comments and a ranked backlog.
- Sprints (plan, start, complete, carry over unfinished items), milestones, Kanban board with drag and drop.
- Seven methodology templates (Agile/Scrum, Waterfall, Iterative, Incremental, V-Model, Spiral, Hybrid) with per-project phases, exit criteria, readiness checks, start/complete/reopen transitions, handoff notifications and history.
- Versioned artifacts with immutable versions, diff, relationships, per-artifact view/edit rules, comments, and approval gates (approve, reject, request changes) with stale-version protection.
- Project overview aggregates; Approvals, Workflow, Artifacts, Backlog, Board, Sprints and Requirements screens.
- Migration 0002 and 16 new backend tests (44 total, SQLite and PostgreSQL). See docs/architecture/PHASE_3_DECISIONS.md.
### Not implemented
- File upload and document library (artifacts hold text or Markdown), email delivery, rendered Markdown, agents and GitHub (later phases).

## Phase 2: Core Platform and Management Dashboard
### Added
- Backend (FastAPI, SQLAlchemy, Alembic): registration, login, rotating refresh tokens, account lockout, password reset tokens, rate limiting, security headers, structured logging, consistent error shape.
- Organizations with admin/member roles, invitations, member management, per-organization data isolation.
- Projects with ten project roles, membership, listing/search/filter/sort/pagination, objectives and scope, optimistic concurrency, archive.
- Organization dashboard (KPIs, health table, recent activity), notifications, per-project activity history, append-only audit log.
- Frontend (Next.js, Tailwind, TanStack Query): sign-in/register/reset pages, app shell, dashboard, project list/create, project workspace (overview, objectives and scope, members, activity), notifications, settings (profile, members, invitations, audit log).
- Backend test suite (28 tests, passing on SQLite and PostgreSQL 16), lint and type-check configuration, Docker Compose for PostgreSQL and Redis, getting-started guide, Phase 2 decision records.
### Not implemented
- Email delivery (reset and invitation tokens are shown or logged instead), GitHub remote, SDLC artifacts, agents, workflows (later phases).

## Phase 1: Product, Requirements and Architecture Foundation
### Added
- Repository scaffold, product requirements, functional specification, permission matrix, wireframes.
- System, agent, workflow and approval architecture; database design; API contracts; security architecture.
- Development guidelines, testing strategy, implementation roadmap.
