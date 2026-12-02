# Phase 8 implementation decisions: analytics, deployment records and release packaging

| ID | Decision | Reason / consequence |
|---|---|---|
| ADR-068 | Analytics are computed on request from recorded data (work items, test executions, findings, agent runs, model calls, deployments). Nothing is stored or pre-aggregated. | Correct by construction and simple. Large organizations may need cached aggregates later. Weekly buckets are built in Python so the same code runs on SQLite and PostgreSQL. |
| ADR-069 | Analytics respect membership: project analytics need project membership; organization analytics cover only projects the caller belongs to; security counts appear only where the caller has `SECURITY_MANAGE`. | An organization admin who is not on a project does not see its numbers. Consistent with Phase 3 visibility rules. |
| ADR-070 | The model comparison is organization-admin only and reports calls, error and invalid-output rates, average and 95th-percentile latency, tokens, and the approval rate of drafts a reviewer has decided on. Fine-tuned versions are listed with their recorded evaluation metrics. It does not rank models or compute cost. | Approval rate and latency depend on the tasks each model was given, and no price table exists. The screen says so rather than declaring a winner. |
| ADR-071 | Prediction readiness in project analytics reuses the Phase 6 leave-one-out self-test (`engineering.example_sets`) and reports whether each estimator beats its baseline. | One source of truth for the ML claims; no new model was added. |
| ADR-072 | Deployments are records entered by people with `DEPLOY_RECORD` (project manager, DevOps engineer). The platform does not deploy, probe servers or receive CI callbacks. | Honest scope: the figures reflect what the team records. An environment is "healthy" when its latest record succeeded. |
| ADR-073 | Delivery health: deployments per week, change failure rate (failed or rolled back over all deployments in the window), and mean time to restore (time from a failed deployment to the next successful one in the same environment; unrestored failures are excluded and the count measured is shown). A deployment dated more than five minutes in the future is refused. | Standard delivery measures with their limits visible. Filter by environment to look at production only. |
| ADR-074 | Production runs as Docker Compose: PostgreSQL (not published), a one-shot `migrate` job, the API and the web app. API and web ports bind to 127.0.0.1; TLS is the job of a reverse proxy in front. Redis is not included because nothing uses it. | Smallest stack that runs the product. No managed-cloud, autoscaling or high availability. |
| ADR-075 | Backend dependencies are pinned in `backend/requirements.lock`; the image installs the lock and then the application with `--no-deps`. | Unpinned resolution took several minutes and failed once on a slow network. Pins make builds reproducible. Refreshing the lock is a manual step (see the deployment guide). |
| ADR-076 | The web image uses Next.js `output: "standalone"`; the API address is a build argument. | A small runtime image. Changing the API address requires a rebuild. |
| ADR-077 | Backups are `pg_dump -Fc` files written by `infrastructure/backup/backup.ps1|sh` with simple retention. Restore always creates a new database; switching over is a documented manual step. | A restore can never silently overwrite live data. Off-host copies and schedules are left to the operator. |

## Verification
- Backend: 115 tests pass on SQLite and PostgreSQL 16; ruff and mypy clean; migration 0007 upgrades, checks, downgrades and upgrades again on PostgreSQL.
- Frontend: typecheck, lint, unit tests and the production build pass. In a browser on a temporary database the organization Analytics page (including the model comparison), the project Analytics page and the Deployments page rendered the seeded data correctly.
- Backup and restore: a dump of the development database was restored into a new database and had the same 24 tables; the scratch database was dropped.

## Not verified or not implemented
- Container build: both images built and the Compose stack ran locally (migrations, health checks, a registration, analytics call and a backup and restore). Pulling packages from PyPI timed out on the first attempts on a slow network, so the Dockerfile sets longer pip timeouts and retries. Not run on a real host, behind a proxy, or with a real model.
- No live traffic, load, or long-running tests; no metrics endpoint, tracing or alerting; no TLS or proxy configuration shipped.
- Prediction accuracy, model quality and fine-tuned model results remain untested on real data (no real provider, dataset or training run exists).
- Cost reporting is not implemented.
