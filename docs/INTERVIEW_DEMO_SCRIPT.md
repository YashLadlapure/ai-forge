# AI-FORGE: interview demo script

A word-for-word walkthrough. Lines marked **SAY** are what you tell the interviewer. Lines marked **RUN** are commands. Lines marked **SHOW** are things to open on screen. Total time: about 20 minutes (10 if you skip the code tour).

Do the setup in Part 0 **before** the interview so nothing downloads while they watch.

---

## Part 0. Prepare (before the interview, 15 minutes)

Open two PowerShell windows and keep Docker Desktop running.

```powershell
git clone https://github.com/YashLadlapure/ai-forge.git C:\dev\ai-forge
cd C:\dev\ai-forge
docker compose up -d postgres redis
```

Window 1 (API):

```powershell
cd C:\dev\ai-forge\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy ..\.env.example ..\.env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Window 2 (website):

```powershell
cd C:\dev\ai-forge\frontend
npm install
npm run dev
```

Then in the browser at http://localhost:3000: register an account, then Settings > AI models > register provider `demo`, model `demo-1`. Create one project (key `BOOK`) with 3 to 4 work items so the screens are not empty. Run one agent once so an approval is waiting.

---

## Part 1. The 60-second pitch

**SAY:**
"AI-FORGE is a platform that manages a software project through the whole life cycle: requirements, planning, design, code, testing, security and deployment. The new part is that AI agents draft the documents and analysis at each stage, but nothing an agent writes counts until a human approves it. I built it in eight phases: design first, then the backend, the frontend, the agents and model router, retrieval over project documents, engineering analytics, GitHub integration, and finally analytics and deployment packaging.

I'll show you it running, then walk through how it is built and the decisions I made."

---

## Part 2. Show it running (5 minutes)

**SHOW** http://localhost:3000/dashboard.

**SAY:** "This is the dashboard. Everything is organized by organization, then project. The first user to register becomes the organization admin."

### 2.1 Planning
**SHOW** a project > Backlog, then Board.
**SAY:** "Work items are epics, stories, tasks and bugs with keys like BOOK-12. The Kanban board moves them between statuses. Edits carry a row version, so two people cannot silently overwrite each other; the second save gets a conflict instead."

**SHOW** Sprints & Milestones, Requirements, Workflow.
**SAY:** "Sprints group items, requirements trace to work items, and the Workflow tab shows which life-cycle stage the project is in."

### 2.2 Artifacts and approvals (the core idea)
**SHOW** Artifacts, then the Approvals page in the sidebar.
**SAY:** "Documents are versioned artifacts. They go through a review gate. This is the central rule of the system: an AI-generated draft is only a draft until a person approves it."

### 2.3 AI agents
**SHOW** AI Agents > run an agent with model `demo-1` > open the run.
**SAY:** "Each agent has a defined job and a model chosen through a model router, so providers like OpenAI, a local Ollama model or a custom fine-tuned model can be swapped without changing agents. For this demo I am using a built-in demo model that returns template text, so the flow works offline. It is not real AI analysis, and it is disabled in production. The output lands as a draft artifact in Approvals."

**SHOW** Approvals > approve the draft.

### 2.4 Project memory
**SHOW** Project Memory > import a short .md file > search.
**SAY:** "Approved documents are chunked and embedded into PostgreSQL with pgvector, and agents retrieve from them. Search only returns what the current user is allowed to read. Offline I use a simple hash embedder; for real quality you switch to Ollama or OpenAI embeddings."

### 2.5 Engineering, quality, security, deployments, analytics
**SHOW** Engineering.
**SAY:** "These are estimates based on similar past items, with a leave-one-out self-test so you can see how reliable they are. It is deliberately simple and explainable, not a black box."

**SHOW** Quality, then Security.
**SAY:** "Test cases and results, and a failed result can raise a bug. Security does a secret scan and a dependency check against osv.dev."

**SHOW** Deployments, then Analytics.
**SAY:** "Deployments are recorded by hand. From them the analytics compute delivery health: deployments per week, change failure rate, and mean time to restore, which are the standard DORA measures. Org admins also get a model comparison."

---

## Part 3. Architecture (5 minutes)

**SHOW** http://localhost:8000/api/docs while you talk.

**SAY:**
"It is a modular monolith. I chose that over microservices because one small team, one database and one deploy is simpler and easier to reason about, and the module boundaries keep it splittable later.

- **Frontend:** Next.js and TypeScript with Tailwind, glassmorphism styling.
- **Backend:** FastAPI with layers: api (routes) calls services (business rules) calls repositories (database access) over SQLAlchemy models. Pydantic validates every request.
- **Database:** PostgreSQL with pgvector, migrations by Alembic. Seven migrations, one per phase of schema change.
- **Auth:** Argon2id password hashing, a 15-minute JWT access token and a rotating 14-day refresh cookie.
- **Authorization:** every query is scoped to the organization, and someone outside it gets a 404 rather than 403 so existence is not leaked. Permissions come from roles through a single `Perm` enum.
- **Integrations:** read-only GitHub token, encrypted at rest with Fernet; webhooks are signature-verified."

**RUN** (optional, to show the project layout):

```powershell
cd C:\dev\ai-forge
dir
dir backend\app
dir docs
```

**SHOW** `backend/app/core/permissions.py` and one service file such as `backend/app/services/deployments.py`.
**SAY:** "Routes stay thin. Rules live in services, so they are testable without HTTP."

---

## Part 4. Proof that it works (3 minutes)

**RUN** (stop the API with Ctrl+C is not needed; use a third window):

```powershell
cd C:\dev\ai-forge\backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\mypy.exe app
```

**SAY:** "About 115 backend tests pass on SQLite and on real PostgreSQL. Ruff and mypy are clean. The frontend has type-checking, lint, unit tests and a production build."

```powershell
cd C:\dev\ai-forge\frontend
npm run lint
npm run build
```

**SAY:** "There is a GitHub Actions workflow running these, a model-training test job, a credential scan and Docker image builds."

---

## Part 5. Deployment (2 minutes)

**SHOW** `docker-compose.prod.yml` and `docs/deployment/DEPLOYMENT_GUIDE.md`.

```powershell
cd C:\dev\ai-forge
copy .env.production.example .env.production
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

**SAY:** "Production runs as four containers: PostgreSQL (not published to the host), a one-shot migration job, the API, and the website. Dependencies are pinned in a lock file. Ports bind to localhost only because TLS is expected to be done by a reverse proxy in front. There are backup and restore scripts, and restore always goes into a new database so it can never overwrite live data."

---

## Part 6. Key decisions (say these when asked "why")

| Question | Answer |
|---|---|
| Why a modular monolith? | One team, one database, simple deploy; boundaries allow splitting later. |
| Why human approval? | AI output can be wrong; the gate keeps accountability with a person. |
| Why a model router? | Avoid lock-in; choose provider per agent and compare them. |
| Why pgvector, not a separate vector DB? | One database to run, back up and secure; permissions apply to the same rows. |
| Why analogy-based predictions? | Explainable, works with small data, and I can test it honestly. |
| Why 404 for outsiders? | Does not reveal that a resource exists. |
| Why compute analytics on request? | Simple and always correct at this scale; caching can come later. |
| Why restore into a new database? | A restore mistake can never destroy live data. |
| Why a read-only GitHub token? | Least privilege; the platform only needs to read. |

---

## Part 7. Be honest about limits (interviewers respect this)

**SAY:** "To be straight about what is and is not proven:

- The demo model is template text. I have not run a real LLM end to end, and the fine-tuning pipeline is code and tests but I never ran it on a GPU or a real dataset.
- GitHub webhooks, the osv.dev lookup and the CI pipeline are written and unit-tested but I have not verified them live.
- The production stack was built and run locally only: no TLS, no Redis, no cloud deployment.
- Deployments are recorded manually, not pulled automatically.

If I had more time I would connect a real model and measure agent quality, automate deployment events from CI, and add TLS and a cloud deploy."

---

## Part 8. Likely follow-up questions

- **How do you prevent one organization seeing another's data?** Every repository query takes the organization from the authenticated user, and non-members get 404. There are tests for cross-organization access.
- **How do you handle concurrent edits?** A `row_version` column; a stale write is rejected with a conflict.
- **How are secrets handled?** Passwords with Argon2id; GitHub tokens encrypted with Fernet using a key from the environment; a credential scan runs in CI and the repo ignores real `.env` files.
- **What would you do first to scale?** Move agent runs from in-process to a job queue (they currently run inside the API process and are marked failed on restart), and cache analytics.
- **What was hardest?** Keeping the approval and permission rules consistent across eight phases, and making Docker builds reliable on a slow network (fixed with a pinned lock file and pip retries).
- **How would you test the AI?** Fixed evaluation sets per agent, compare models with the built-in comparison view, and always keep the human gate.

---

## Cheat sheet: stop and clean up

```powershell
# Ctrl+C in both windows, then:
cd C:\dev\ai-forge
docker compose down
```

Further reading in the repo: `docs/PROJECT_GUIDE.md` (every phase and decision), `docs/GETTING_STARTED.md`, `docs/deployment/DEPLOYMENT_GUIDE.md`.
