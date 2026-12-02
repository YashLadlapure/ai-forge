# Deployment guide

AI-FORGE runs as four containers: PostgreSQL with pgvector, a one-shot migration job, the API and the web app. This guide covers a single-host deployment with Docker Compose. It does not include TLS, a load balancer or high availability.

## What you need
- A Linux or Windows host with Docker and Docker Compose.
- A domain (or two) and a reverse proxy that terminates HTTPS in front of the web port and the API port. The web app and the API may share a registrable domain (for example `forge.example.com` and `api.forge.example.com`); the sign-in cookie is sent to the API, so keep them on the same site.
- A way to reach a language model: an OpenAI key, a local Ollama, or your own OpenAI-compatible server. Production refuses the offline demo model and the offline `hash` embedder.

## First deployment
1. Copy `.env.production.example` to `.env.production` and fill every value. Generate secrets with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. The database password is placed in a URL, so use letters, digits, `-` and `_` only.
2. Start the stack:
   ```
   docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
   ```
   `migrate` runs `alembic upgrade head` and exits; the API starts only after it succeeds.
3. Check it: `GET /health/live` and `GET /health/ready` on the API port (ready also checks the database). `docker compose ... ps` shows container health.
4. Point the reverse proxy at `127.0.0.1:3000` (web) and `127.0.0.1:8000` (API). Both ports are bound to the local host only.
5. Open the web address and register. The first account creates the organization and becomes its admin.
6. In **Settings**, register the models you use and, for GitHub, save a read-only token. In GitHub, add each repository's webhook using the URL and secret shown when you link it. `AIFORGE_PUBLIC_API_URL` must be the address GitHub can reach.

The web app contains the API address at build time. If it changes, rebuild with `--build`.

## Upgrading
1. Take a backup (below).
2. `git pull`, then run the same `up -d --build` command. The migration job applies new migrations before the new API starts.
3. Rolling back code is safe only if the migration is also rolled back (`alembic downgrade <revision>` run in the backend image) or you restore the backup taken in step 1.

Backend dependencies are pinned in `backend/requirements.lock`. To refresh it, build the image from `pyproject.toml` in a scratch container, run `pip freeze`, remove the `ai-forge-backend` line, and commit the result after running the tests.

## Backups and restore
- Back up: `infrastructure/backup/backup.ps1` (Windows) or `backup.sh` (Linux). It writes a compressed `pg_dump` to `backups/` and keeps the newest 14. Schedule it daily (Task Scheduler or cron) and copy the files off the host. Backups contain all project data, including encrypted GitHub tokens; protect them like the database.
- Keep `.env.production` safe separately. Without `AIFORGE_CREDENTIAL_ENCRYPTION_KEY` the stored GitHub tokens and webhook secrets cannot be read and must be entered again.
- Restore into a **new** database first: `restore.ps1 -File backups\aiforge-....dump -Database aiforge_restore` (or `restore.sh`). Inspect it with `psql`. To switch over: stop the API and web containers, rename the live database (`ALTER DATABASE aiforge RENAME TO aiforge_old`), rename the restored one to `aiforge`, start the containers, then drop the old one when satisfied.
- Test a restore before you need one. The backup and restore scripts were exercised on a development database; a restore from a production host has not been rehearsed.
- Not backed up: nothing outside the database. Uploaded documents are converted to draft artifacts and stored in the database; originals are not kept.

## Monitoring
- `GET /health/live` (process up) and `GET /health/ready` (database reachable) are unauthenticated and reveal no detail. Point an uptime checker at them.
- The API logs one structured JSON line per request with a request id; read them with `docker compose logs backend`.
- Inside the product, the **Deployments** tab holds deployments your team records, and the **Analytics** tab turns them into frequency, failure rate and time to restore. These are records, not live probes.
- There is no metrics endpoint, tracing or alerting yet.

## Security notes
- Secrets come from the environment only; the app refuses to start in production with a default or short secret or without a credential encryption key.
- Run the credential scan before releases: `python backend/scripts/scan_repo.py`.
- The database is not published to the host. Keep it that way.
