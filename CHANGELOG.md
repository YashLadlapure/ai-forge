# Changelog

## [Unreleased] — Phase 3: Project Workspace and Adaptive SDLC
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
