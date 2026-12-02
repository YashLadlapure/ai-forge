# Phase 2 implementation decisions and deviations from the Phase 1 design

This file records where the implemented Phase 2 differs from, or narrows, the Phase 1 design documents. Design documents describe the target; this file describes what exists.

| ID | Decision | Reason / consequence |
|---|---|---|
| ADR-008 | Roles and permissions live in code (`backend/app/core/permissions.py`), not in `roles` / `permissions` / `role_permissions` tables. Roles are stored as strings on `organization_members.org_role` and `project_members.roles`. | Phase 2 needs a fixed catalog; tables add migration and caching cost with no editing UI. Tables or artifact-level overrides arrive in Phase 3 when custom grants are needed. |
| ADR-009 | A user's active organization is the first membership. The access token carries `org`; refresh tokens store the organization. | Multi-organization switching is not built; the schema already supports several memberships. |
| ADR-010 | Objectives, scope and other project fields are versioned with `projects.row_version` (compare-and-swap, `409 stale_version`), not as artifact versions. | The artifact/version tables arrive in Phase 3; these fields will be migrated into artifacts then. |
| ADR-011 | Projects store a methodology key from the seven supported values. `/methodologies` returns a static list. | Workflow templates, stages and gates are Phase 3. |
| ADR-012 | Invitations: the admin receives the invite token once in the API response and shares it manually. Password-reset tokens are logged only when `AIFORGE_ENV=development`. | No email provider chosen yet (decision D4). Nothing is emailed. |
| ADR-013 | The auth rate limiter is an in-process sliding window. | Correct for one API process; must move to Redis before running several replicas. |
| ADR-014 | The organization dashboard shows only data that exists (project counts, health, delayed, recent activity, unread notifications). Widgets for later phases are returned in an `unavailable` list with the reason. | No invented numbers. |
| ADR-015 | Tenant isolation is enforced in repositories and service checks (every query filters by organization and, for projects, by membership). Non-members get `404`. PostgreSQL row-level security is not enabled yet. | Planned hardening in Phase 7. |
| ADR-016 | Org admins do not automatically see every project; they see projects they are members of. | Least privilege, as in PERMISSIONS.md. Admins can add themselves through project managers or by creating projects. |
| ADR-017 | Unit/API tests run on in-memory SQLite for speed. The suite can run against PostgreSQL with `AIFORGE_TEST_DB_URL`. | PostgreSQL verification depends on Docker/PostgreSQL being available; see status in the roadmap. |

## Implemented API surface (Phase 2)

`/api/v1`: `auth/register|login|refresh|logout|forgot-password|reset-password`, `me` (GET, PATCH), `org/members` (GET, PATCH, DELETE), `org/invitations` (POST), `org/audit-logs` (GET), `org/people` (GET, for pickers), `methodologies`, `dashboard`, `projects` (CRUD + archive), `projects/{id}/members`, `projects/{id}/activity`, `notifications` (list, read, read-all). Health: `/health/live`, `/health/ready`. Interactive docs: `/api/docs`.

Differences from `API_CONTRACTS.md`: refresh is cookie-only (no body token); `GET /me` returns the session user with organization; `DELETE /projects/{id}` archives (soft delete); activity for the organization is shown through the dashboard rather than a separate endpoint.
