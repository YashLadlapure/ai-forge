# Getting started (Windows 11, PowerShell)

Everything below is run from `C:\dev\ai-forge` unless noted. Install once: Git, Node.js 20+, Python 3.12, Docker Desktop.

## 1. Start the database and cache

Docker Desktop must be running (whale icon in the tray, status "Engine running").

```powershell
docker compose up -d postgres redis
docker compose ps
```
Expected: both services `running` / `healthy`. If you see `failed to connect to the docker API`, open Docker Desktop and wait until it finishes starting.

## 2. Backend (API on http://localhost:8000)

```powershell
cd C:\dev\ai-forge\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy ..\.env.example ..\.env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
Check: open http://localhost:8000/health/ready (expects `{"status":"ok","database":"up"}`) and http://localhost:8000/api/docs.
Edit `..\.env` first if you changed the database password in `docker-compose.yml`; `AIFORGE_DB_URL` must match.

## 3. Frontend (http://localhost:3000)

```powershell
cd C:\dev\ai-forge\frontend
npm install
npm run dev
```
Open http://localhost:3000, choose **Create account**, and register. The first registrant creates the organization and becomes its admin.

## 4. Tests and checks

```powershell
cd C:\dev\ai-forge\backend
.\.venv\Scripts\python.exe -m pytest          # API tests (SQLite, no Docker needed)
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\mypy.exe
```
To run the same tests against PostgreSQL: `$env:AIFORGE_TEST_DB_URL="postgresql+psycopg://aiforge:change-me@127.0.0.1:5432/aiforge_test"` (create that database first; adjust the port if you changed `AIFORGE_DB_PORT`), then run pytest.

```powershell
cd C:\dev\ai-forge\frontend
npm run lint
npm run build
```

## Password reset in development
No email provider is configured yet. In development the reset token is written to the API server log (look for `DEV ONLY password reset token`). Invitations show their token once in the Settings > Members screen; send it to the person yourself.

## Troubleshooting
- `ModuleNotFoundError`: you are using the wrong Python. Always call `.\.venv\Scripts\python.exe`.
- `connection refused` on port 5432: the database container is not running (step 1).
- `ports are not available` or `port is already allocated` for 5432: another PostgreSQL is using it. Set `AIFORGE_DB_PORT` (for example `55432`) before `docker compose up -d postgres redis`, and use that port in `AIFORGE_DB_URL`.
- Slow or hanging connections to `localhost` on Windows: use `127.0.0.1` in the database URL.
- Browser shows a CORS error: the frontend must be on `http://localhost:3000` (see `AIFORGE_CORS_ORIGINS`).
- Port already in use: stop the other process or pass another `--port` / `-p`.

## Using the AI agents (Phase 4)

Agents need at least one registered model. In the app, open **Settings > AI models** as an organization admin.

- **Try it with no key:** register provider `demo`, model `demo-1`. It returns template text so you can see the whole flow; it is not real analysis and is disabled in production.
- **OpenAI:** set `AIFORGE_OPENAI_API_KEY` in `.env` (backend only), restart the API, then register provider `openai` with a model name your key can use.
- **Ollama:** install Ollama, pull a model (for example `ollama pull llama3.1:8b`), keep `AIFORGE_OLLAMA_BASE_URL` at `http://localhost:11434`, then register provider `ollama` with the exact model tag.

Then open a project, go to **AI Agents**, run an agent, and approve the draft it creates under **Approvals**. Runs execute inside the API process, so restarting the API marks unfinished runs as failed.

## Project memory (Phase 5)

Open a project and choose **Project Memory**. Import a document (txt, md, pdf, docx) and it becomes a draft artifact; once it is approved it can be found by search and used by agents. Search shows only what you may read.

- **No setup:** the default `hash` embedder works offline but only matches shared words. Fine for trying the flow, not for judging quality, and it is refused when `AIFORGE_ENV=production`.
- **Better retrieval:** set `AIFORGE_EMBEDDING_PROVIDER=ollama` and `AIFORGE_EMBEDDING_MODEL=nomic-embed-text` (768 dimensions) or `openai` with an embedding model. Then use **Rebuild index**.
- **PostgreSQL** needs pgvector. The Docker image `pgvector/pgvector:pg16` includes it; migration 0004 enables the extension.
- **Your own fine-tuned model:** see `model-training/README.md`. Serve it behind an OpenAI-compatible endpoint, set `AIFORGE_CUSTOM_LLM_BASE_URL`, and register provider `custom` under **Settings > AI models**. Record its version and evaluation under **Settings > Fine-tuned model versions**.

## Quality, security and GitHub (Phase 7)

- **Test cases:** open a project, choose **Quality**, add test cases (or import them from a succeeded Testing agent run) and record results. A failed result can create a bug.
- **Security scans:** choose **Security**. "Scan for secrets" checks artifacts and work items you can see. For dependencies, paste a `requirements.txt` (exact `==` pins) or `package.json`; names and versions are sent to osv.dev.
- **GitHub:** an organization admin opens **Settings > GitHub** and saves a fine-grained token with read-only access. The token is encrypted with `AIFORGE_CREDENTIAL_ENCRYPTION_KEY` (set it in production).
- **Link a repository:** in a project, **Code > Link repository** (`owner/name`). Copy the webhook URL and secret shown once into the repository's Settings > Webhooks (content type JSON; events: pull requests, pushes, check runs). GitHub must be able to reach `AIFORGE_PUBLIC_API_URL`; on a laptop use a tunnel.
- **How links are made:** a work item key such as `BOOK-12` in a pull request title, branch name or commit message links it to that item. You can also add or remove links on the work item.
- **CI:** `.github/workflows/ci.yml` runs the same checks as above once the repository is on GitHub. `python backend/scripts/scan_repo.py` runs the credential scan locally.

## Analytics and deployments (Phase 8)

- **Analytics** in the sidebar shows figures across your projects; each project also has an **Analytics** tab. Organization admins also see the model comparison.
- **Deployments** (project tab): project managers and DevOps engineers record each deployment by hand. The tab and the analytics turn those records into frequency, failure rate and time to restore.
- **Running in production:** see [DEPLOYMENT_GUIDE](deployment/DEPLOYMENT_GUIDE.md).

