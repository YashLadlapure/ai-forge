# Phase 3 implementation decisions and deviations from the Phase 1 design

Design documents describe the target; this file describes what exists after Phase 3.

| ID | Decision | Reason / consequence |
|---|---|---|
| ADR-014 | One `work_items` table holds requirements, epics, stories, tasks, subtasks and bugs, with a `type` column and parent rules in the service. | One set of endpoints, filters, ranking and comments instead of six near-identical tables. Requirement-only fields (`requirement_kind`) are nullable. |
| ADR-015 | Methodology templates are defined in code (`backend/app/core/workflows.py`) and copied into `workflow_stages` per project. Existing projects get stages lazily on first workflow read. | Templates change with releases; the copy lets a project's progress survive template edits. Custom templates are not built. |
| ADR-016 | A phase completes only when its exit criteria are met: required artifact types exist (approved when the phase needs approval) and the previous phase is complete. Starting a phase is allowed whenever the previous one is complete. | Gives the "workflow readiness" check a concrete meaning without a rules engine. |
| ADR-017 | Artifacts are text (Markdown) stored as immutable `artifact_versions`. A revision must name the `base_version`; a mismatch returns 409. An in-review artifact is locked. | Version safety without merge logic. Binary upload is not built. |
| ADR-018 | Artifact permissions support `view` and `edit` only, deny wins, an allow list restricts. Project managers and the owner are never locked out. Hidden artifacts return 404. | Smallest rule set that supports role-based artifact visibility. |
| ADR-019 | Approvals: reject and request-revision need comments; self-approval is blocked unless the requester is the only project manager; deciding a superseded version returns 409. | Keeps a human second look where one exists without blocking solo projects. |
| ADR-020 | Work item keys (`DEMO-12`) come from an atomic `projects.item_counter` increment. Rank is a float and a move takes the midpoint. | No gaps or races; ranks can be rebalanced later if precision runs out. |
| ADR-021 | The approvals list filters by artifact visibility in Python after the query. | Fine at current scale; move into SQL if queues grow large. |
| ADR-022 | Artifact content is shown as plain text, not rendered Markdown. | Avoids a renderer dependency and its sanitising burden for now. |

## Known limits
Documents/uploads, email, Markdown rendering, custom workflow templates and agent-created artifacts are not part of Phase 3.
