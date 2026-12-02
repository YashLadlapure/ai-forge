# AI-FORGE

AI-powered end-to-end SDLC automation and project management platform: one organization dashboard, multiple project workspaces, nine specialist AI agents, multiple AI models, one connected SDLC, human-controlled decisions.

## Status

**Phase 2 — Core Platform and Management Dashboard** (in review): sign-in, organizations, roles, projects, dashboard, notifications and audit log, backed by PostgreSQL.
Agents, SDLC artifacts and workflows arrive in later phases. See [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md) for the eight-phase plan and current status.

## Documentation index

| Area | Document |
|---|---|
| Product | [PRODUCT_REQUIREMENTS](docs/product/PRODUCT_REQUIREMENTS.md), [FUNCTIONAL_SPECIFICATION](docs/product/FUNCTIONAL_SPECIFICATION.md), [PERMISSIONS](docs/product/PERMISSIONS.md), [WIREFRAMES](docs/product/WIREFRAMES.md) |
| Architecture | [SYSTEM_ARCHITECTURE](docs/architecture/SYSTEM_ARCHITECTURE.md), [AGENT_ARCHITECTURE](docs/architecture/AGENT_ARCHITECTURE.md) |
| Workflows | [WORKFLOW_DESIGN](docs/workflows/WORKFLOW_DESIGN.md) |
| Database | [DATABASE_DESIGN](docs/database/DATABASE_DESIGN.md) |
| API | [API_CONTRACTS](docs/api/API_CONTRACTS.md) |
| Security | [SECURITY_ARCHITECTURE](docs/security/SECURITY_ARCHITECTURE.md) |
| Engineering | [DEVELOPMENT_GUIDELINES](docs/DEVELOPMENT_GUIDELINES.md), [TESTING_STRATEGY](docs/testing/TESTING_STRATEGY.md) |

Documents for later phases (RAG, ML, deployment, etc.) are created in the phase that implements them.

## Repository layout

`frontend/` Next.js app · `backend/` FastAPI app · `model-training/` custom LLM pipeline · `infrastructure/` Docker, CI/CD, monitoring · `docs/` design docs · `.github/workflows/` CI.

## Setup

Follow [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md). Copy `.env.example` to `.env` and never commit it.
