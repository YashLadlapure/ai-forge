# Phase 6 implementation decisions: engineering agents, predictions and engineering intelligence

| ID | Decision | Reason / consequence |
|---|---|---|
| ADR-045 | The six remaining agents (coding, testing, security, documentation, DevOps, monitoring) use the Phase 4 contract: validated JSON, platform-rendered Markdown, draft artifact, human approval. | One execution path, one approval path, nothing new to secure. |
| ADR-046 | No agent executes code, runs tests, scans, calls GitHub or changes infrastructure. Coding, security and DevOps output is text with a "not run, not applied" notice. | The isolated sandbox designed in Phase 1 does not exist yet. Running untrusted generated code without it is unsafe. Execution and GitHub arrive with Phase 7. |
| ADR-047 | Five artifact types were added: code_proposal, security_report, documentation, devops_plan, health_report. | Each agent's output needs its own type for filtering and approval. |
| ADR-048 | The security prompt requires evidence for each finding and a "not assessed" list; findings carry a confidence rating. | Reduces invented vulnerabilities. It does not prevent them: a person must verify every finding. |
| ADR-049 | The monitoring agent is given a metrics snapshot computed by the platform (`AgentDefinition.context`) and told to answer `unknown` when data is thin. | The model interprets real numbers instead of imagining them. The snapshot is computed as the requester, so it respects their visibility. |
| ADR-050 | `work_items.completed_at` is set when an item enters the final column and cleared on reopen. Existing items stay NULL. | Cycle time needs a recorded time; guessing from `updated_at` would be wrong. The metrics say how many items are counted. |
| ADR-051 | Predictions (effort, bug risk, late delivery) use analogy: a similarity-weighted vote of the five most similarly worded finished items in the same project. No stored model, no new dependency. | Few teams have enough data for trained models; analogy is explainable item by item and cannot leak data across projects. Similarity is lexical, not semantic. |
| ADR-052 | Every prediction is tested leave-one-out on the project's own finished items against a naive baseline (median points, or base rate). It is marked reliable only if it beats the baseline, and unavailable under 20 examples. | A figure without a measured track record is labelled as such. Labels: effort = story points; bug risk = a bug is a child of, or linked to, the item; late = finished after its due date. |
| ADR-053 | Change impact is a graph walk: artifacts via derived_from, implements and verifies (the changed item's dependants), work items via blocks, implements and children; "relates" is shown one hop out. Approved artifacts and finished items are flagged for review. | Deterministic and explainable. Hidden artifacts are skipped entirely, so neither titles nor counts leak. |
| ADR-054 | Metrics are computed on request from live tables; nothing is cached or stored. | Simple and always current; revisit if projects grow large. |

## What was and was not verified
- Backend: 95 tests pass on SQLite and PostgreSQL 16; ruff and mypy clean; migration 0005 upgrades, checks, downgrades and upgrades again on PostgreSQL.
- Browser: on a seeded temporary database the Engineering page and the item predictions card rendered with correct figures.
- Agents are tested with the offline demo model and scripted providers only. The quality of real model output for these six agents is untested.
- The predictions were tested on synthetic items with a clear word-to-points pattern. How well they work on a real project is unknown and likely weaker.
- There are no trained ML models. "Effort, risk and defect models" are analogy estimators with a built-in self-test.
