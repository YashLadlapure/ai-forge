# AI-FORGE — Testing Strategy

Status: Phase 1 plan. No tests exist yet (no code).

| Layer | Tooling | Scope |
|---|---|---|
| Unit | pytest; Vitest/Jest + Testing Library | services, workflow evaluator, approval rules, permission checks, schema validators |
| Integration | pytest + real Postgres/Redis (Docker) | repositories, transactions, migrations up/down, approval apply, job handlers |
| API | pytest + httpx | auth flows, CRUD, pagination, error shapes, contract match with OpenAPI |
| End-to-end | Playwright | login, project creation, requirement → approval, designer→developer→tester visibility |
| Security | Semgrep, pip-audit, npm audit, gitleaks, Trivy; dedicated authz tests | see SECURITY_ARCHITECTURE |
| AI | recorded/fixture providers for determinism; separate opt-in live provider tests | schema validation, retry/fallback, prompt-injection fixtures, provenance recording |
| RAG | labeled retrieval set | recall@k/MRR, permission-leak tests (must be zero) |
| ML | held-out splits | task-appropriate metrics; "untrained" state tests |

## Mandatory test themes
1. **Tenant isolation:** user in org A/project A cannot read/modify anything in org B or project B (every new endpoint).
2. **Permissions:** matrix in PERMISSIONS.md encoded as table-driven tests; four-eyes rule.
3. **Approvals:** stale version → 409/STALE; transactional apply; rejected never replaces approved; audit event written.
4. **Artifact versioning:** immutability, revision flow, diff.
5. **Workflow:** transitions, readiness, handoff conditions, blocked states.
6. **Failure recovery:** provider down → platform still works; job retry/idempotency.
7. **Honesty:** UI/API return "unavailable/not trained" instead of invented numbers.

Real external integrations (OpenAI, GitHub, Ollama) are never reported as tested unless a live run happened and is recorded.
