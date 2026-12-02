# AI-FORGE

AI-powered end-to-end SDLC automation and project management platform: one organization dashboard, multiple project workspaces, nine specialist AI agents, multiple AI models, one connected SDLC, human-controlled decisions.

## Status

**Phase 8 — Analytics, deployment and release** (in review): analytics across projects and the organization, a model comparison dashboard, deployment records with delivery-health figures, production Docker images and Compose file, backup and restore scripts and a deployment guide. Built on **Phase 7 — Quality, security scans and GitHub** (in review): test cases and results, secret and dependency scans with triage, a read-only GitHub integration with signed webhooks that links pull requests and CI state to work items, and a CI workflow. Built on **Phase 6 — Engineering agents and intelligence** (in review): coding, testing, security, documentation, DevOps and monitoring agents (text proposals only), an engineering dashboard, change-impact analysis and self-testing effort, bug-risk and lateness predictions. Built on **Phase 5 — Custom LLM and project memory** (in review): permission-aware retrieval over approved project documents with pgvector, document import, retrieval evaluation, agents grounded on project memory, a registry for fine-tuned models, and a dataset, QLoRA and evaluation pipeline in `model-training/` (no model has been trained yet). Built on **Phase 4 — AI agent framework and model integrations** (in review): OpenAI and Ollama providers behind a model router, an agent registry, background runs with history and provenance, and the Requirements, Planning and Architecture agents whose drafts go through human approval. Built on **Phase 3** (project workspace and adaptive SDLC): backlog, board, sprints, milestones, requirements, methodology-specific workflows with exit criteria, versioned artifacts and approval gates, on top of the Phase 2 platform (sign-in, organizations, roles, projects, dashboard, audit log).
The remaining agents, RAG, the custom model and GitHub arrive in later phases. See [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md) for the eight-phase plan and current status.

## Documentation index

| Area | Document |
|---|---|
| Product | [PRODUCT_REQUIREMENTS](docs/product/PRODUCT_REQUIREMENTS.md), [FUNCTIONAL_SPECIFICATION](docs/product/FUNCTIONAL_SPECIFICATION.md), [PERMISSIONS](docs/product/PERMISSIONS.md), [WIREFRAMES](docs/product/WIREFRAMES.md) |
| Architecture | [SYSTEM_ARCHITECTURE](docs/architecture/SYSTEM_ARCHITECTURE.md), [AGENT_ARCHITECTURE](docs/architecture/AGENT_ARCHITECTURE.md) |
| Workflows | [WORKFLOW_DESIGN](docs/workflows/WORKFLOW_DESIGN.md) |
| Database | [DATABASE_DESIGN](docs/database/DATABASE_DESIGN.md) |
| API | [API_CONTRACTS](docs/api/API_CONTRACTS.md) |
| Security | [SECURITY_ARCHITECTURE](docs/security/SECURITY_ARCHITECTURE.md) |
| Start here | [PROJECT_GUIDE](docs/PROJECT_GUIDE.md) — how it works, phase by phase, with each decision |
| Engineering | [DEVELOPMENT_GUIDELINES](docs/DEVELOPMENT_GUIDELINES.md), [TESTING_STRATEGY](docs/testing/TESTING_STRATEGY.md) |

Documents for later phases (RAG, ML, deployment, etc.) are created in the phase that implements them.

## Repository layout

`frontend/` Next.js app · `backend/` FastAPI app · `model-training/` custom LLM pipeline · `infrastructure/` Docker, CI/CD, monitoring · `docs/` design docs · `.github/workflows/` CI.

## Setup

Follow [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md). Copy `.env.example` to `.env` and never commit it.
