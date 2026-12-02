# AI-FORGE — Product Requirements Document (PRD)

Status: Phase 1 draft for owner review. Describes **intended** product; nothing is implemented yet.

## 1. Vision

An intelligent project-management and software-engineering platform for internal teams. It combines Jira-style project management with AI-assisted SDLC execution, multi-agent orchestration, project-specific memory (RAG), traditional ML, model evaluation and human governance.

> One organization dashboard. Multiple project workspaces. Nine specialist AI agents. Multiple AI models. One connected SDLC. Human-controlled decisions.

## 2. Core product principles

1. **Works without AI.** All project management features function when AI providers are down. Agents extend, never replace, the base platform.
2. **Human control.** Agents create *proposals*; humans approve. No silent overwrite of approved artifacts.
3. **One source of truth.** PostgreSQL holds all projects, artifacts, permissions. Vector storage is only a retrieval index.
4. **Connected data.** Requirement → Epic → Story → Task → Design → Code → Test → Defect → Release is traceable.
5. **Honesty.** No fabricated metrics, fake success responses, or decorative controls.
6. **Tenant isolation.** Organization and project boundaries are enforced server-side everywhere, including retrieval.

## 3. Target users

Project Managers, Business Analysts, Requirements Engineers, Architects, UI/UX Designers, Frontend/Backend/Full-Stack Developers, QA Engineers, Security Engineers, DevOps Engineers, Data Analysts, ML Engineers, Organization Administrators.

## 4. Product structure

- **Level A — Organization dashboard:** projects (total/active/completed/delayed/at-risk), health, milestones, capacity and workload, risks/blockers, quality, coverage and defects, pending approvals, agent activity, notifications, recent activity, engineering-intelligence metrics. Shows only authorized data.
- **Level B — Project workspace** (15 sections): Overview, Objectives & Scope, Requirements, Backlog & Tasks, Sprint Planning, Architecture & Design, Development & GitHub, Testing & QA, Security, DevOps & Releases, Analytics & ML, Documents, AI Agents, Approvals, Activity History. All share one project context.

## 5. Five pillars

1. **Adaptive SDLC workflow engine** — per-project methodology (Agile/Scrum, Waterfall, Iterative, Incremental, V-Model, Spiral, Hybrid) from reusable templates; configurable phases, stages, dependencies, entry/exit criteria, required artifacts, approval gates, conditional transitions, history.
2. **Central AI orchestrator + 9 agents** — Requirements, Planning & Estimation, Architecture & Design, Coding, Testing & QA, Security, Documentation, DevOps, Monitoring & Engineering Intelligence.
3. **RAG & project memory** — pgvector, permission-aware retrieval, source references, prompt-injection-safe context.
4. **ML engineering intelligence** — effort estimation, risk assessment, defect prediction (scikit-learn); no invented metrics; "not trained" states.
5. **Testing, security, DevOps, cloud** — automated tests, static/dependency/secret/container scanning, CI/CD, logging, health checks, backup, release management.

## 6. Multi-model AI

Three execution options behind one provider-independent router: (a) custom fine-tuned SDLC LLM (LoRA/QLoRA of an open model), (b) OpenAI GPT (backend-only key), (c) Ollama-hosted local models. Model comparison module with reproducible evaluation and human review; never display fabricated scores.

## 7. Governance

Every important AI change → approval proposal (PENDING → APPROVED / REJECTED / REVISION_REQUESTED). Artifact lifecycle DRAFT → SUBMITTED FOR REVIEW → PENDING APPROVAL → APPROVED → SUPERSEDED. Optimistic concurrency on apply. Automatic phase handoff when prerequisites are met — but handoff never bypasses approvals.

## 8. Reference project

"Bookstore Management System": customer registration/login, catalog, search (title/author/ISBN), cart, checkout, orders, inventory, returns. Used to demo the full flow and Change Impact Intelligence (return window 7 → 14 days).

## 9. Scope and out-of-scope (initial)

In scope: everything in the master specification, delivered over 8 phases.
Out of scope initially: microservices, MongoDB, dedicated graph DB, training a foundation model from scratch, any claim of compliance/certification without evidence.

## 10. Success criteria

Per-phase acceptance gates (see IMPLEMENTATION_ROADMAP.md): features implemented, tests pass, quality/security checks pass, docs/migrations/API contracts updated, PR reviewed by a human before merge. Final: deployable, documented, tested release.

## 11. Open decisions (need owner input before the phase that depends on them)

| # | Decision | Needed by |
|---|---|---|
| D1 | Cloud target (AWS vs Azure) | Phase 8 |
| D2 | Base model for custom LLM and available GPU | Phase 5 |
| D3 | GitHub App vs OAuth App | Phase 7 (design assumes GitHub App) |
| D4 | Email provider for password recovery/notifications | Phase 2 |
| D5 | Self-registration vs invite-only org join | Phase 2 (design assumes first user creates org, others by invitation) |
| D6 | Repo location: currently inside OneDrive; recommend moving to a non-synced path (e.g. `C:\dev\ai-forge`) before Phase 2 | Phase 2 |
