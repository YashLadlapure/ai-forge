# AI-FORGE — Security Architecture

Status: Phase 1 design. No security claims are made about unimplemented controls. Verification basis: OWASP ASVS, OWASP Top 10, NIST SSDF. No certification/compliance is claimed.

## 1. Threat model summary (STRIDE-oriented)

| Asset | Main threats | Controls |
|---|---|---|
| Credentials/tokens | brute force, theft, replay | Argon2id, rate limiting + lockout backoff, short access token, rotating refresh with reuse detection, httpOnly/Secure/SameSite cookies |
| Tenant data | cross-tenant read/write (IDOR) | server-side scoping in every repository, 404 for foreign IDs, mandatory cross-tenant tests, optional Postgres RLS |
| Approved artifacts | silent tampering | immutable versions, approval-only apply, optimistic concurrency, audit log |
| AI provider keys, GitHub keys | leakage | env/managed secrets, backend-only, encrypted at rest, never in logs/prompts/responses/frontend bundle |
| LLM pipeline | prompt injection via documents/comments, data exfiltration, over-privileged agents | untrusted-data framing, schema validation, proposal-only agents, tool allow-lists, no shell/SQL, permission-filtered RAG |
| Uploads | malware, zip bombs, parser exploits | type/size allow-list, content sniffing, isolated parsing, storage outside web root, hash recording |
| Webhooks | forgery/replay | HMAC SHA-256 verification (constant-time), delivery-ID dedupe |
| Audit trail | tampering | append-only table (no UPDATE/DELETE grants), separate from app logs |

## 2. Authentication
Argon2id (tuned parameters documented), password policy + breach-resistant length rules, email verification (D4), password recovery with single-use short-lived hashed tokens, access token 15 min, refresh token 14 days rotating with family revocation on reuse, logout revokes family, MFA (TOTP) architecture reserved (`mfa_secret_enc`).

## 3. Authorization
Layered: (1) authenticated principal → (2) organization membership → (3) project membership & roles → (4) permission verb (PERMISSIONS.md) → (5) artifact-level override → (6) four-eyes rule on approvals. Implemented as FastAPI dependencies that build an `AuthContext`; services assert permissions; repositories enforce scope. Deny by default. Authorization decisions for sensitive actions are audited.

## 4. API hardening
Pydantic validation on all inputs, parameterized SQL only (no string-built SQL), request-size limits, upload limits, strict CORS allow-list, security headers (CSP, HSTS in prod, X-Content-Type-Options, frame protections), generic error messages with `request_id`, rate limits (stricter on auth), CSRF protection for cookie-authenticated refresh endpoint, no stack traces to clients.

## 5. Secrets and data protection
`.env` for local only (git-ignored; `.env.example` has no values), managed secrets in production, encryption of stored third-party credentials (AES-GCM via vetted library, key rotation plan), TLS everywhere in production, DB and object-storage backups encrypted, PII minimized in logs, log redaction filter.

## 6. AI security
Prompt versions in repo; retrieved content wrapped as data with explicit instruction hierarchy; output schema validation and length limits; agents' tool allow-lists and project-bound context; sandbox (no network, no secrets, CPU/memory/time limits, read-only FS) for any code execution; model outputs rendered as text; human approval for sensitive actions; per-run provenance for forensics; no user secrets sent to external LLMs — redaction pass before provider calls (documented limitation: OpenAI receives project content the user authorizes).

## 7. Supply chain and scanning (Phase 7, started earlier in CI)
Dependency pinning with lockfiles; `pip-audit`/`npm audit`; Semgrep (or equivalent) SAST; secret scanning (gitleaks/GitHub); Trivy container scans; Dependabot; signed-commit/branch protection recommended; SBOM optional.

## 8. Logging and audit
Structured logs with request/job IDs. `audit_logs` records authentication events, permission changes, approvals, artifact state changes, config changes, agent runs, admin actions. Activity feed and notifications exclude secrets and restricted content.

## 9. Security checklist per phase (gate)
- [ ] New endpoints have authn + authz + tenant-scope tests
- [ ] Inputs validated; outputs encoded
- [ ] No secrets in code/logs/fixtures (`git diff` + scanner)
- [ ] Dependencies reviewed
- [ ] Audit events added for sensitive actions
- [ ] Docs updated with *actual* status; known gaps listed

## 10. Known gaps at Phase 1
Everything above is design only. No control is implemented or tested yet.
