# Changelog

## [Unreleased] — Phase 2: Core Platform and Management Dashboard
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
