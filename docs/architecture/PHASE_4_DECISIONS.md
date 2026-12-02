# Phase 4 implementation decisions and deviations from the Phase 1 design

| ID | Decision | Reason / consequence |
|---|---|---|
| ADR-023 | Runs execute in a worker thread started after the HTTP response (FastAPI background task), not in Celery. Unfinished runs are marked failed at API start. | One process, no broker to run for a beginner setup. Runs do not survive a restart and do not scale across replicas; move `execute_run` behind a Celery task when needed. The function already takes only ids. |
| ADR-024 | No LangGraph. A run is a fixed sequence: load inputs, call router, validate, draft, submit. | The sequence is linear; a graph engine adds a dependency without a benefit yet. |
| ADR-025 | Agent output is saved as a draft artifact (new, or a new version of a chosen artifact) and submitted to the Phase 3 approval gate. There is no separate proposal table. | Reuses versions, diff, permissions and approvals. The AI draft is attributed to the requesting user as author, with the agent and model in the version note and in `agent_runs`. |
| ADR-026 | Agents act with the requester's permissions. Allowed roles per agent are defined in code; project managers may run all. | No standing authority for agents; matches PERMISSIONS.md section 6. |
| ADR-027 | Models are registered per organization in `model_configs`. Provider credentials come from environment settings only. | Keys never enter the database, API responses or prompts. |
| ADR-028 | Invalid output gets one corrective retry on the same model, then the run fails. Transient provider errors retry with backoff, then fall back to the next enabled model. Permanent provider errors fall back immediately. | Matches the Phase 1 rule "never fabricate". Every attempt is stored in `model_calls`. |
| ADR-029 | The `demo` provider returns schema-shaped placeholder text. It is available only outside production and is labelled as such. | Lets the whole flow be tried and tested with no key or GPU. It must never be presented as analysis. |
| ADR-030 | Run history is visible to the requester and project managers only. | A run's input and output can include material other members may not view. |
| ADR-031 | Output is rendered to Markdown by the platform from validated JSON; the model never supplies the Markdown. | Free text stays text and the structure is guaranteed. |

## Not verified
OpenAI and Ollama were tested with mocked HTTP responses and request-shape assertions. No live call was made, so output quality, token accounting and JSON-mode behaviour on real models are unverified.

## Known limits
No cost figures, no streaming, no creation of work items from an approved plan, no agents 4-9, no retrieval context (Phase 5).
