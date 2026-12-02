# AI-FORGE — Development Guidelines

## Tooling (verified on the owner's machine, 2026-12-02)
Git 2.53 · Node 24.14 / npm 11.11 · Python 3.12.10 · Docker 29.6 · Ollama 0.40. **Missing:** GitHub CLI (`gh`) — needed to create PRs from the terminal (`winget install GitHub.cli`), otherwise create PRs on github.com.

## Branching
- `main` is protected on GitHub (require PR, passing checks, 1 human review; no force-push). Never commit directly to `main` after the initial scaffold.
- One branch per phase: `feature/phase-0N-<name>` (list in master spec §14.1). Small logical commits inside.
- Commit format: `type(scope): summary` (feat, fix, docs, test, chore, refactor, ci). Never commit secrets, datasets, or model weights.
- End of phase: tests + lint + type check + secret check + diff review → push → PR → **human review** → merge → tag/changelog.

## Code standards
- Python: type annotations everywhere, Ruff (lint+format), mypy (strict on `app/`), pytest. Layering per SYSTEM_ARCHITECTURE §3. No business logic in routers. Repositories always tenant-scoped.
- TypeScript: `strict`, ESLint, Prettier, Zod for all external data; no `any` without comment; feature-folder structure.
- Validate all external input; return consistent error shape; no fake success responses; no stub UI controls.
- Dependencies: add only with reason; pin via lockfiles.
- Migrations: Alembic revision per schema change, reversible where feasible, committed with code.

## Environment variables
Prefix `AIFORGE_`; documented in `.env.example`; only `NEXT_PUBLIC_*` reach the browser and must never be secret. Local `.env` is ignored by Git.

## Quality gates (every phase)
1. Unit + integration tests pass. 2. Ruff, mypy, ESLint, tsc clean. 3. Secret scan clean. 4. Authz/tenant tests for new endpoints. 5. Docs/API contract/migrations updated. 6. Completion report written with Completed / Partial / Not implemented / Blocked / Not tested.

## Windows 11 notes
Use PowerShell. Prefer Docker Compose for Postgres/Redis. Repo currently lives in OneDrive — recommend relocating to `C:\dev\ai-forge` before Phase 2 to avoid sync conflicts with `node_modules`/`.git` (decision D6). Line endings: add `.gitattributes` with `* text=auto` in Phase 2.
