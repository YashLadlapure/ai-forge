# AI-FORGE: how the project works, phase by phase

This is the one document to read first. It explains what AI-FORGE is, how the pieces fit together, what each of the eight phases added, and why each important decision was made. It also says plainly what has and has not been verified.

The detailed records stay in their own files (linked at the end of each phase). This guide is the story that connects them.

---

## 1. What AI-FORGE is

AI-FORGE is a web platform for running a software project from idea to release. People manage requirements, tasks, sprints, documents, tests, security checks, GitHub activity and deployments in one place. AI agents help by drafting things (requirements, plans, designs, code proposals, test cases and so on), but **a person always approves what an agent produces**.

Two ideas drive almost every design choice:

1. **People stay in charge.** Agents propose; humans approve. Agents never get more access than the person who asked them.
2. **Report only what is real.** Figures come from recorded data. When there is not enough data, the screen says so instead of guessing.

### Technology

| Part | Choice |
|---|---|
| Frontend | Next.js (App Router), React, Tailwind CSS, TanStack Query, React Hook Form with Zod, Recharts; Apple-style "glass" look |
| Backend | FastAPI (Python), SQLAlchemy 2, Alembic migrations, Pydantic v2 |
| Database | PostgreSQL with the pgvector extension (SQLite is used for fast tests) |
| AI | A model router over OpenAI, Ollama, your own OpenAI-compatible model, and an offline demo model |
| Packaging | Docker images and Docker Compose |

### Repository map

| Path | What is there |
|---|---|
| `backend/app/api` | HTTP routes only; they call services |
| `backend/app/services` | Business rules and transactions |
| `backend/app/repositories` | Database queries, always limited to the caller's organization |
| `backend/app/models` | Database tables (SQLAlchemy) |
| `backend/app/schemas` | Request and response shapes |
| `backend/app/agents`, `orchestration` | The nine agents, model router, providers, run execution |
| `backend/app/rag`, `ml` | Project memory (search) and the prediction code |
| `backend/app/scanning`, `integrations` | Secret and dependency scans; the GitHub client |
| `backend/migrations` | Database migrations 0001 to 0007 |
| `backend/tests` | 115 automated tests |
| `frontend/src` | Screens, components, API client |
| `model-training/` | Dataset checks and a fine-tuning pipeline (separate from the platform) |
| `infrastructure/backup` | Backup and restore scripts |
| `docs/` | Product, architecture, API, database, security, testing, deployment documents |

---

## 2. The big picture

### How a request travels

```
Browser (Next.js)
   │  REST calls to /api/v1 with a short-lived access token
   ▼
api/        checks the token, parses the request
   ▼
services/   applies the rules (permissions, versions, workflow)
   ▼
repositories/  queries the database, always filtered by organization
   ▼
PostgreSQL
```

Routes never touch the database directly. Services own the rules and decide when a change is saved. This keeps each rule in one place.

### Who may do what

- **Organizations** hold everything. A user belongs to an organization as `org_admin` or `org_member`.
- **Projects** have members, and each member has one or more of ten roles (project manager, business analyst, architect, designer, developer, QA engineer, security engineer, DevOps engineer, data/ML engineer, viewer).
- **Permissions** are defined in one file (`core/permissions.py`) as named permissions per role. Services check them.
- **Isolation:** every query filters by organization, and project queries filter by membership. If you are not a member, the project looks like it does not exist (404), so its existence is not revealed.

### The artifact and approval loop

Most project knowledge is stored as **artifacts**: versioned text documents such as requirements, designs, test plans. Each change creates a new immutable version. To make something official, someone submits it for **approval**; a reviewer approves, rejects, or asks for changes. AI agents plug into exactly this loop, which is why they needed no special approval machinery.

---

## 3. Phase by phase

### Phase 1: Product, requirements and architecture foundation

**Goal:** decide what to build before writing code.

**Delivered (documents only):** product requirements, functional specification, the roles and permission matrix, wireframes for every screen, system and agent architecture, database design, API contracts, security architecture, development guidelines, testing strategy and a roadmap.

**Key decisions**

| Decision | Why |
|---|---|
| Build a **modular monolith**, not microservices | One deployable unit is far easier to build, test and run for a small team. Clear module boundaries let parts be split later. |
| **PostgreSQL is the source of truth**; pgvector is only a search index | Data can always be rebuilt from the tables; the index is disposable. |
| Four decisions were left open for the owner: cloud target, base model and GPU, GitHub App or OAuth, email provider | They were not needed until later phases. How each was finally settled is in section 4. |
| **Eight phases, one at a time**, each ending with a report and an explicit approval | Keeps the work reviewable and stops half-finished features from piling up. |

Details: `docs/product/`, `docs/architecture/SYSTEM_ARCHITECTURE.md`, `docs/IMPLEMENTATION_ROADMAP.md`.

---

### Phase 2: Core platform

**Goal:** a working, secure application shell.

**Delivered:** registration and sign-in, organizations, invitations, projects with roles, an organization dashboard, notifications, an audit log, and the first set of screens.

**How sign-in works:** passwords are hashed with Argon2id. Signing in returns a 15-minute access token plus a refresh token in a cookie that rotates on every use (14 days). Five failed attempts lock the account for 15 minutes, and sign-in endpoints are rate limited.

**Key decisions**

| Decision | Why |
|---|---|
| Roles and permissions live **in code**, not in database tables | Simple, versioned with the code, and easy to test. Custom roles are not needed yet. |
| A user's active organization is their first membership | Multi-organization switching is not needed yet; the schema already allows it. |
| Edits to project fields use a **row version** (compare and swap); a stale edit returns 409 | Two people editing the same project cannot silently overwrite each other. |
| Invitation and reset tokens are shown once or logged in development; **no email is sent** | No email provider had been chosen. Nothing breaks without it, but users must pass tokens on by hand. |
| The rate limiter lives **in the process** | Correct for one API process; it must move to Redis before running several copies. |
| The dashboard shows **only data that exists**; future widgets are listed as "unavailable" with a reason | No invented numbers. |
| Org admins see only projects they belong to | Least privilege. |
| Tests use in-memory SQLite, and can run on PostgreSQL by setting `AIFORGE_TEST_DB_URL` | Fast everyday runs, with a real-database check when needed. |

Details: `docs/architecture/PHASE_2_DECISIONS.md`.

---

### Phase 3: SDLC workspace

**Goal:** the project-management core: work, planning, documents and approvals.

**Delivered:** work items (requirements, epics, stories, tasks, subtasks, bugs), a ranked backlog, a Kanban board, sprints and milestones, seven methodology templates (Agile/Scrum, Waterfall, Iterative, Incremental, V-Model, Spiral, Hybrid) with phases and exit criteria, versioned artifacts, per-artifact access rules, and approval gates.

**Key decisions**

| Decision | Why |
|---|---|
| **One `work_items` table** for all item types, with parent rules in the service | One set of endpoints, filters, ranking and comments instead of six near-identical ones. |
| Methodology templates are **defined in code** and copied into each project | Templates can improve with releases without rewriting existing projects. |
| A phase completes only when its **exit criteria** are met (required artifacts exist, approved where needed) | The workflow means something instead of being a checklist nobody enforces. |
| Artifacts are **text (Markdown)**, stored as **immutable versions**; a revision must name the version it is based on, otherwise 409; an artifact in review is locked | Version safety without merge logic. |
| Artifact access has two rules, **view and edit**; deny wins; project managers and the owner are never locked out; hidden artifacts return 404 | The smallest rule set that supports role-based access. |
| Approvals: rejecting or asking for changes **requires a comment**; you cannot approve your own request unless you are the only project manager; deciding an outdated version returns 409 | Keeps a human second look and stops approving something that has since changed. |
| Item keys such as `DEMO-12` come from an **atomic counter**; board order is a float and a move takes the midpoint | No gaps or races. |
| Artifact content is shown as plain text | Avoids a Markdown renderer and its sanitising burden for now. |

Not built: file uploads (until Phase 5), email.

Details: `docs/architecture/PHASE_3_DECISIONS.md`, `docs/workflows/WORKFLOW_DESIGN.md`.

---

### Phase 4: AI agent framework

**Goal:** let AI help, safely, through the approval loop that already exists.

**Delivered:** a common provider interface (OpenAI, Ollama, offline demo), a **model router**, an agent registry, background runs with history, and three agents: Requirements, Planning and Estimation, Architecture and Design.

**How an agent run works:** gather the chosen inputs, build a prompt, call the router, validate the answer against a schema, render it as Markdown, save it as a **draft artifact**, and submit it for approval. Reviewer comments can be fed into a re-run.

**Key decisions**

| Decision | Why |
|---|---|
| Runs execute in a **worker thread** after the HTTP response, not in Celery; unfinished runs are marked failed when the API restarts | No message broker to operate. The cost is that runs do not survive a restart. |
| **No agent-graph framework**; a run is a fixed sequence | The sequence is linear; a framework would add a dependency with no benefit. |
| Agent output becomes a **normal draft artifact** that goes through the existing approval gate; no separate "proposal" table | Reuses versions, diff, permissions and approvals, so agents cannot bypass any of them. |
| **Agents act with the requester's permissions**; allowed roles per agent are set in code | Agents hold no standing authority. |
| Provider keys come from **environment settings only**, never the database, API responses or prompts | A leaked database or prompt cannot leak keys. |
| Invalid output gets one corrective retry on the same model, then fails; temporary errors retry with backoff, then fall back to the next enabled model | Resilient without hiding problems. Broken output is never silently repaired. |
| The **demo provider** returns placeholder text, is labelled as such, and is refused in production | Lets everything be tried and tested with no key or GPU, without ever passing as real AI. |
| The model returns structured JSON; **the platform renders the Markdown** | Free text stays text and the structure is guaranteed. |
| Run history is visible to the requester and project managers only | A run's inputs and outputs can include material other members may not view. |

Details: `docs/architecture/PHASE_4_DECISIONS.md`, `docs/architecture/AGENT_ARCHITECTURE.md`.

---

### Phase 5: Project memory (RAG) and custom model pipeline

**Goal:** let agents ground answers in the project's own approved documents, and prepare for a fine-tuned model.

**Delivered:** project memory with search, document import (txt, md, pdf, docx), retrieval evaluation, agents that cite their sources, a registry of fine-tuned model versions, and a separate `model-training/` pipeline.

**How project memory works:** approved artifacts are split into heading-aware chunks of about 900 characters, turned into vectors, and stored with pgvector. Search returns the passages most similar to the question, and agent runs can add the top five to their prompt. The sources are recorded on the run.

**Key decisions**

| Decision | Why |
|---|---|
| Memory is built **from artifacts**, keyed by artifact and version | Versions, approvals and access rules already exist there. |
| Indexing is **lazy and synchronous** (on first search or status read) | No worker to run. Large projects will make the first search slow. |
| Only the **current, approved** version is indexed and searched by default | Agents ground on what people accepted, not on drafts. |
| **Access filtering happens inside the database query** | A hidden document never reaches ranking or a prompt. Filtering after ranking would risk leaks. |
| Vectors are a fixed **768 dimensions**; OpenAI is asked for 768 and Ollama must use a 768-dimension model | A fixed column size keeps the database simple. |
| The default embedder is an **offline hash**: lexical, not semantic, and refused in production | Works with no key. Its scores must not be read as semantic quality. |
| Imported documents become ordinary draft artifacts; the original file is **not stored** | Reuses permissions and approval; there is no file store yet. |
| **Retrieval evaluation** (recall@k, MRR) is built in | Retrieval quality should be measured, not assumed. |
| A fine-tuned model is served by **any OpenAI-compatible endpoint** and added as the `custom` provider | No serving code in the platform. |
| A model version cannot be promoted without recorded **evaluation metrics** | Stops an unevaluated model being promoted. |
| Training code lives in `model-training/` with its own tests and dependencies | The platform runs without a GPU stack. |

Honest limit: **no model has been trained**. There is no dataset, and the training script has never run on a GPU.

Details: `docs/architecture/PHASE_5_DECISIONS.md`, `model-training/README.md`.

---

### Phase 6: Engineering agents and intelligence

**Goal:** the remaining six agents, plus delivery metrics and predictions.

**Delivered:** Coding, Testing and QA, Security, Documentation, DevOps and Monitoring agents; an Engineering dashboard (open work, bugs, cycle time, sprint delivery, risky items, approval waits, agent usage); change-impact analysis; effort, bug-risk and lateness predictions.

**Key decisions**

| Decision | Why |
|---|---|
| The six agents use the **same contract** as Phase 4: validated JSON, platform-rendered Markdown, draft artifact, human approval | One path, one approval flow. |
| **No agent runs code, runs tests, scans, calls GitHub or changes infrastructure**; output is text marked "not run, not applied" | The isolated sandbox designed in Phase 1 does not exist. |
| The Security agent must give evidence for each finding and list what it did not assess | Reduces invented vulnerabilities, though a person must still verify. |
| The Monitoring agent receives **metrics computed by the platform** and must answer "unknown" when data is thin | The model interprets real numbers instead of imagining them. |
| `completed_at` is recorded when an item enters the final column | Cycle time needs a real timestamp; guessing from the last update would be wrong. Older items stay empty. |
| Predictions use **analogy**: the five most similarly worded finished items in the project vote | Few teams have enough data for a trained model. No stored model, no new dependency. |
| Every prediction is **tested leave-one-out against a naive baseline** and is marked reliable only if it beats it; under 20 examples it is unavailable | Never present a guess as insight. |
| Change impact is a **graph walk** over relationships and links, respecting artifact visibility | Shows what to re-check when something changes. |
| Metrics are **computed on request**, not cached | Simple and always current. |

Details: `docs/architecture/PHASE_6_DECISIONS.md`.

---

### Phase 7: Quality, security scans and GitHub

**Goal:** connect the plan to the code and the tests.

**Delivered:** a read-only GitHub integration; test cases and recorded results; secret and dependency scans with triage; Quality, Security and Code screens; a CI workflow.

**How GitHub works:** an organization admin saves a read-only token. Linking a repository to a project produces a webhook URL and a one-time secret to paste into GitHub. GitHub then sends signed events (pull requests, pushes, CI check results). When a work item key such as `BOOK-12` appears in a PR title, branch name or commit message, the item is linked, and the PR state and CI result show on the item.

**Key decisions**

| Decision | Why |
|---|---|
| A **read-only token** instead of the GitHub App from the Phase 1 design | An App needs a registered application, a private key and a public URL that could not be set up or tested here. A token gives the same data with far less setup, and switching later changes one module. |
| Tokens and webhook secrets are **encrypted at rest**; production refuses to start without an encryption key | A database copy alone must not reveal credentials. |
| The platform **only reads** from GitHub | Keeps the token least-privilege; no write-action risk. |
| The webhook is public but verified by **HMAC signature**, compared in constant time; every failure returns the same 401; redeliveries are ignored by delivery id | Callers cannot learn which repositories exist, and retries are harmless. |
| Links are made by **key matching**, and can also be added or removed by hand | No code changes needed in the repositories. A key in an unrelated sentence can create a wrong link, so removal is easy. |
| A new **`SECURITY_MANAGE`** permission guards findings and scans | Findings can reveal weak points; other roles should not see them. |
| The secret scanner is **pattern-based** and never stores the secret (only a 4-character prefix and the length); it reads only what the caller may view | A scanner that stored secrets would become the leak. |
| The dependency scan takes a **pasted manifest** and asks osv.dev; the screen says that names and versions leave the system | No repository checkout needed, and the data flow is disclosed. |
| Findings are **de-duplicated**; a fixed finding found again is reopened; accepted risk and false positive **need a written note** | Repeated scans do not flood the list, and dismissals leave a reason. |
| Test results are **recorded by people**; nothing runs tests on the server | The sandbox still does not exist. Pass rate reflects what testers recorded. |

Details: `docs/architecture/PHASE_7_DECISIONS.md`.

---

### Phase 8: Analytics, deployment and release

**Goal:** see how the project is doing, and make the product runnable for real.

**Delivered:** project and organization analytics, a model comparison, deployment records with delivery-health figures, production Docker images and Compose file, backup and restore scripts, and the deployment guide.

**Key decisions**

| Decision | Why |
|---|---|
| Analytics are **computed on request** from recorded data, with weekly buckets built in Python so the same code runs on SQLite and PostgreSQL | Correct by construction. Very large organizations may later need cached aggregates. |
| Analytics **respect membership**; security counts need `SECURITY_MANAGE` | Same visibility rules as everywhere else. |
| The **model comparison** (org admins) shows calls, error rate, latency, tokens and approval rate, but **does not rank models or show cost** | Approval rate and latency depend on the tasks each model was given, and there is no price table. The screen explains this. |
| Prediction readiness **reuses the Phase 6 self-test** | One source of truth for the ML claims. |
| Deployments are **records entered by people** (project managers and DevOps engineers, new `DEPLOY_RECORD` permission); the platform deploys nothing and probes nothing | Honest scope: figures reflect what the team records. |
| **Delivery health** = deployments per week, change failure rate, mean time to restore (to the next success in the same environment) | Standard measures, with their limits visible (unrestored failures are excluded and the count measured is shown). |
| Production runs as **Docker Compose**: PostgreSQL (not published), a one-shot migration job, the API, the web app; ports bind to 127.0.0.1; TLS is left to a reverse proxy; no Redis because nothing uses it | The smallest stack that runs the product. |
| Backend dependencies are **pinned in `requirements.lock`** | Unpinned resolution took minutes and once failed; pins make builds reproducible. |
| Backups are `pg_dump` files; **restore always creates a new database** | A restore can never silently overwrite live data. |

Details: `docs/architecture/PHASE_8_DECISIONS.md`, `docs/deployment/DEPLOYMENT_GUIDE.md`.

---

## 4. How the open questions from Phase 1 were settled

| Question | What happened |
|---|---|
| D1: cloud target (AWS or Azure) | Not chosen. Phase 8 ships a single-host Docker Compose setup that runs anywhere Docker runs. |
| D2: base model and GPU | Not chosen. The platform accepts any OpenAI-compatible model; the training pipeline exists but has never run. |
| D3: GitHub App or OAuth | Neither. A read-only personal access token (Phase 7). |
| D4: email provider | Not chosen. Tokens are shown once in the response or logged in development; nothing sends email. |

---

## 5. Patterns that repeat across the project

- **Everything goes through the approval loop.** Agent output, imported documents and revisions are all artifacts with versions and reviewers.
- **Permissions are checked in services, and visibility is enforced in queries.** Hidden things are not merely hidden in the UI; they never leave the database for the wrong person.
- **Concurrency is handled with versions.** Row versions on projects and work items, base versions on artifacts; a stale change returns 409.
- **Secrets stay out of data and logs.** Provider keys come from the environment, integration credentials are encrypted, scans store only a prefix.
- **Numbers are honest.** Unavailable widgets say why; predictions are tested against a baseline; the model comparison states what it cannot say.
- **Each phase is verified before the next starts:** tests (SQLite and PostgreSQL), lint, type checks, a credential scan, and a look at the real screens in a browser.

---

## 6. What is verified, and what is not

**Verified**
- 115 backend tests pass on SQLite and on PostgreSQL 16; ruff and mypy are clean; migrations 0001 to 0007 apply, check, downgrade and re-apply.
- The frontend type-checks, lints, passes its unit tests and builds.
- The main screens were exercised in a browser against seeded data.
- Both Docker images build and the production Compose stack runs locally: migrations, health checks, a registration and analytics call, and a backup followed by a restore into a new database.
- A scan of the tracked files for credentials finds nothing.

**Not verified or not built**
- **No real AI model was used.** Everything was tested with the offline demo model, scripted providers and mocked HTTP. Output quality for all nine agents is unknown.
- **No model has been trained**; there is no dataset and no GPU run.
- **Prediction accuracy** is unmeasured on a real project; the self-test protects against overclaiming but is not proof.
- **GitHub and osv.dev** were never called live. Webhooks were tested with locally signed payloads.
- **The CI workflow has never run**, and the stack has not run on a real host behind a proxy.
- Not implemented: running tests or code (no sandbox), GitHub write actions, email delivery, cost reporting, metrics, tracing and alerting, TLS configuration, high availability, Celery and Redis workers, stored copies of uploaded originals.

---

## 7. Known rough edges

- The decision records for Phases 2 and 3 reuse some of the same numbers (ADR-014 to ADR-017). Refer to them by phase file.
- Several scale limits were accepted on purpose and are marked in the decision records: in-process rate limiting, synchronous indexing, approval lists filtered in Python, analytics computed on request.

---

## 8. Where to go next

- **To run it locally:** `docs/GETTING_STARTED.md`.
- **To run it in production:** `docs/deployment/DEPLOYMENT_GUIDE.md`.
- **To understand a rule:** the phase decision file linked in each section above.
- **To see every endpoint:** `docs/api/API_CONTRACTS.md`, or the live OpenAPI page at `/api/docs` on a running API.
- **To see who can do what:** `docs/product/PERMISSIONS.md`.
