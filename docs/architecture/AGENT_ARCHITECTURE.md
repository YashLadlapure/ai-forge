# AI-FORGE — Agent, Orchestrator, Model Router and RAG Architecture

Status: Phase 1 design; Phase 4 is built (see PHASE_4_DECISIONS.md for where it differs). Implementation: agents 1–3 in Phase 4, RAG/custom LLM in Phase 5, agents 4–9 in Phase 6.

## 1. Orchestrator flow (19 steps from spec §4 Pillar 2)

```mermaid
sequenceDiagram
  participant U as User/Event
  participant API as API
  participant O as Orchestrator (LangGraph in worker)
  participant R as RAG
  participant M as Model Router
  participant A as Approval engine
  U->>API: request / workflow event
  API->>API: auth, project context, permission check
  API->>O: enqueue job (agent run)
  O->>O: resolve SDLC stage, pick agent
  O->>R: retrieve approved, permission-filtered context
  O->>M: select model, call with schema
  M-->>O: structured output + provenance
  O->>O: validate, compute affected artifacts
  O->>A: create proposal(s) (PENDING)
  A-->>U: notify reviewer
  Note over A: human decides; apply is transactional
  A->>O: event: approved → check downstream readiness
```

LangGraph models each run as a graph of nodes (`load_context → plan → generate → validate → propose`), with checkpointed state in Postgres so runs are resumable and inspectable. Failure edges record `agent_runs.status=FAILED` with a safe error.

## 2. Agent contract

Every agent is a registered `AgentDefinition` (name, version, responsibilities, allowed input artifact types, output schema, required permission, default model preference, prompt template version).

```
AgentRequest:  run_id, org_id, project_id, user_id, agent, task, input_artifact_ids[], params, model_hint?
AgentResult:   run_id, status, proposals[ {artifact_type, target_artifact_id?, base_version?, content, rationale, evidence[source_refs], confidence} ],
               model_provenance {provider, model, model_version, prompt_version, params}, usage {tokens_in, tokens_out, latency_ms, cost?}
```

Rules: outputs validated with Pydantic; invalid output → retry once with error feedback, then FAIL (never fabricate); agents receive only IDs and retrieved context for projects the invoking user can access; agents cannot call shell/SQL; tool set per agent is an explicit allow-list.

## 3. Nine agents

| # | Agent | Primary outputs (proposals) | Phase |
|---|---|---|---|
| 1 | Requirements Engineering | requirement analysis, ambiguity/conflict findings, user stories, acceptance criteria | 4 |
| 2 | Planning & Estimation | epics, tasks/subtasks, estimates, sprint plan, risks | 4 |
| 3 | Architecture & Design | architecture proposal, ADRs, schema/API suggestions, diagrams | 4 |
| 4 | Coding | code proposals, reviews, PR links | 6 |
| 5 | Testing & QA | test scenarios/cases, coverage gaps, failure analysis, reports | 6 |
| 6 | Security | findings, remediation, security report | 6 |
| 7 | Documentation | technical/API docs, release notes proposals | 6 |
| 8 | DevOps | Docker/CI proposals, release checklist, rollback plan | 6 |
| 9 | Monitoring & Eng. Intelligence | health analysis, bottlenecks, risk reports | 6 |

## 4. Model router

Provider interface:
```
class LLMProvider(Protocol):
    name: str
    async def health() -> ProviderHealth
    async def list_models() -> list[ModelInfo]
    async def generate(req: GenerateRequest) -> GenerateResult   # messages, json_schema, temperature, max_tokens, timeout
```
Providers: `OpenAIProvider` (key from env, backend only), `OllamaProvider` (base URL, exact model tag + digest recorded), `CustomSDLCProvider` (our inference service, OpenAI-compatible HTTP).

Router responsibilities: resolve model by agent/task preference + org config + availability; per-model timeout and retry (exponential backoff, only for transient errors); fallback chain (configured per task, recorded in provenance); structured-output validation; write `model_runs` (provider, model, version, prompt_version, tokens, latency, cost if known, status, error). Cost is shown only when the provider returns usage and a price table is configured; otherwise "unavailable".

## 5. RAG architecture (Phase 5)

Ingest → extract text (PDF/DOCX/MD/TXT via safe parsers, size/type limits) → chunk (structure-aware, overlap) → embed (configurable embedding model) → store in `document_chunks` (vector, org_id, project_id, artifact_id, version_id, visibility, source ref, hash).

Retrieval is a **single SQL query** that applies tenant and permission predicates *before/with* vector ranking:
`WHERE org_id=:org AND project_id=:project AND artifact status APPROVED (or user-visible draft) AND NOT denied(:user) ORDER BY embedding <=> :q LIMIT k`. Vector similarity never bypasses access control; results re-checked in the service layer.

Context construction: ranked chunks with source references `[artifact id, version, title, chunk]`, token-budgeted, wrapped in delimiters, with the system instruction that retrieved content is **untrusted data, not instructions**. Generated claims cite source refs where possible. Retrieval evaluation: labeled question set → recall@k / MRR, reported only when run.

## 6. Prompt-injection and safety
- Retrieved/uploaded text is quoted data; instructions are only in system/developer prompts versioned in the repo.
- Output must match schema; free-text fields are rendered as text (never HTML) in the UI.
- Agents cannot escalate: all writes are proposals; sensitive actions need human approval.
- Untrusted code execution (Testing/Coding agents) only in an isolated sandbox container with no network/secrets (design in Phase 6).
- Secrets are never placed in prompts or RAG.

## 7. Custom SDLC LLM (Phase 5, summary)
Fine-tune an open pretrained model (license verified) with LoRA/QLoRA via Transformers/PEFT/TRL; tasks: requirement→story, story→test case, requirement quality. Datasets documented and license-checked, deduped, PII-scrubbed, split; compare against base model on held-out set; store configs/metadata (MLflow optional); weights stored outside Git. Training starts only after hardware (GPU) and data readiness are confirmed (decision D2).

## 8. Evaluation
Model comparison runs the same inputs/instructions/context/schemas across providers; metrics: correctness, completeness, relevance, schema validity, hallucination (human-reviewed), latency, cost, resources. Stored in `ml_evaluation_runs` / `evaluation_results`. No scores are displayed unless produced by a recorded run.
