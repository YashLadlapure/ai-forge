# Phase 7 implementation decisions: quality, security scans and GitHub integration

| ID | Decision | Reason / consequence |
|---|---|---|
| ADR-055 | GitHub is connected with a read-only personal access token per organization, not a GitHub App. | The Phase 1 design called for an App. An App needs a registered application, a private key and an installation flow that cannot be set up or tested without a GitHub account and a public URL. A fine-grained read-only token gives the same data with far less setup. Moving to an App later changes only `integrations/github.py` and the connection screen. |
| ADR-056 | The token and each webhook secret are stored encrypted (Fernet). The key is derived from `AIFORGE_CREDENTIAL_ENCRYPTION_KEY`, or from the JWT secret in development. Production refuses to start without a key of 32 or more characters. | A database dump alone must not reveal credentials. Rotating the key makes stored values unreadable, so tokens must be re-entered. |
| ADR-057 | The platform only reads from GitHub. It never pushes, merges, comments or changes settings. | Keeps the token least-privilege and removes a whole class of abuse. Write actions are not implemented. |
| ADR-058 | Each repository link gets its own generated webhook secret, shown once. `POST /webhooks/github` is public and authenticated only by HMAC-SHA256 (`X-Hub-Signature-256`), compared in constant time against every link for that repository. Every failure returns the same 401 `invalid_signature`. | Unknown repositories, wrong secrets and malformed signatures are indistinguishable to a caller. Payloads over 1 MB are refused. The endpoint is not rate limited yet. |
| ADR-059 | Redeliveries are ignored using the `X-GitHub-Delivery` id. | GitHub retries; handlers must be idempotent. |
| ADR-060 | Pull requests, branches and commits are linked to a work item when a key such as `BOOK-12` appears in a pull request title, branch or body, or in a commit message. Links can also be added and removed by hand. CI state comes from `check_run` events. | No code needs to be changed in the repositories. Matching is textual, so a key in an unrelated sentence can create a wrong link; links can be removed. |
| ADR-061 | `Perm.SECURITY_MANAGE` (project manager, security engineer, DevOps engineer) guards findings and scans. The quality summary shows security counts only to those roles. | Findings can reveal where weak points are. Other roles should not see them. |
| ADR-062 | The secret scanner is pattern based (cloud keys, tokens, private key headers, assigned secrets). A hit stores a four-character prefix and the length, never the value. It reads only artifacts the caller may view, plus work item descriptions. | A scanner that stored secrets would become the leak. Unknown credential shapes are missed; it is a safety net, not a guarantee. |
| ADR-063 | The dependency scan accepts a pasted `requirements.txt` (exact pins only) or `package.json` and asks osv.dev. Package names and versions leave the system. The screen says so. | No repository checkout or package manager is needed. Version ranges are skipped or approximate and counted as skipped. |
| ADR-064 | Findings are de-duplicated by fingerprint. A finding marked fixed that is found again is reopened. Accepted risk and false positive need a written note. | Repeated scans must not flood the list, and silent dismissal must leave a reason. |
| ADR-065 | Test cases and executions are recorded by people. Cases can be imported once from a succeeded Testing agent run (idempotent). A failed execution can create a bug work item. | Nothing executes code on the server. Pass rate reflects what testers recorded. |
| ADR-066 | The quality summary counts requirement coverage, results, pass rate, open bugs, open pull requests with failing checks and, for permitted roles, open findings. | One honest overview from recorded data; no invented scores. |
| ADR-067 | CI (`.github/workflows/ci.yml`) runs backend tests with PostgreSQL, ruff, mypy and a migration round trip; frontend typecheck, lint, tests and build; model-training tests; dependency advisories; and a repository credential scan (`backend/scripts/scan_repo.py`). | The same checks used locally. The workflow has never run because there is no remote. |

## Verification
- Backend: 110 tests pass on SQLite and PostgreSQL 16; ruff and mypy clean; migration 0006 upgrades, checks, downgrades and upgrades again on PostgreSQL.
- Frontend: typecheck, lint, 6 unit tests and the production build pass. In a browser, on a temporary database, the Quality, Security and Code pages, the GitHub settings section and the git links card on a work item rendered and a repository link and a branch link worked.
- Repository credential scan: 0 findings in 117 tracked files.

## Not verified or not implemented
- GitHub calls and webhooks were tested with mocked HTTP and locally signed payloads only. No real token, repository or webhook delivery was used.
- The osv.dev lookup was tested with a mocked transport.
- The CI workflow has not run.
- Not implemented: running tests or code, sandboxes, GitHub write actions, GitHub App authentication, webhook rate limiting, scanning repository contents (only pasted manifests, artifacts and work items).
