# AI-FORGE — Workflow, Approval, Handoff, Artifact and Impact Design

## 1. Methodology templates

A template defines phases → stages, transitions, entry/exit criteria, required artifacts, role responsibilities, default agents, approval gates. Projects copy a template into their own `workflow_definition` and may customize.

| Methodology | Structure | Board/planning |
|---|---|---|
| Agile/Scrum | Backlog → Sprint Planning → Sprint (Dev → Test → Review) → Release; iterates | Backlog, sprints, Kanban |
| Waterfall | Requirements → Design → Implementation → Verification → Deployment → Maintenance; sequential gates | Phase gates, milestones |
| Iterative | Repeated cycles of Plan → Design → Build → Evaluate; each cycle refines whole product | Iteration plans |
| Incremental | Increments each go Requirements → Design → Build → Test → Release; parallel increments allowed | Increment backlog |
| V-Model | Requirements↔Acceptance tests, System design↔System tests, Module design↔Unit tests, converge at Implementation | Verification traceability required |
| Spiral | Cycles: Objectives → Risk analysis → Engineering → Evaluation/Planning | Risk register mandatory |
| Hybrid | Waterfall-style gates up front + Scrum sprints for build | Both |

Example default stage chain (generic): Requirements → Architecture & Design → Development → Testing → Security → DevOps & Release → Monitoring.

## 2. Workflow definition model

`workflow_stages` (key, name, phase, order, entry_criteria[], exit_criteria[], required_artifact_types[], responsible_roles[], assigned_agents[], approval_gate?, parallel_group?) and `workflow_transitions` (from, to, condition expression, requires_approval). Criteria are declarative (artifact-type APPROVED, task-set done %, defect threshold, manual sign-off). Conditions are evaluated by a safe, whitelisted evaluator — **no arbitrary code**.

Stage status: NOT_READY → READY → IN_PROGRESS → BLOCKED | COMPLETED. Every change writes `workflow_history`.

## 3. Artifact lifecycle

```mermaid
stateDiagram-v2
  [*] --> DRAFT
  DRAFT --> SUBMITTED: author submits
  SUBMITTED --> PENDING_APPROVAL: reviewer assigned
  PENDING_APPROVAL --> APPROVED: approve / edit+approve
  PENDING_APPROVAL --> REJECTED: reject
  PENDING_APPROVAL --> DRAFT: revision requested
  APPROVED --> SUPERSEDED: newer version approved
  REJECTED --> [*]
```
Rejected versions stay in history and never replace the approved one. Editing an APPROVED artifact creates a new DRAFT **revision** (new version row); the approved version remains current until the revision is approved. Diff view compares versions; impact view lists downstream artifacts.

## 4. Approval engine

States: `PENDING → APPROVED | REJECTED | REVISION_REQUESTED` (+ `STALE` when base version moved, + `CANCELLED`). Reviewer actions: approve, edit-and-approve (edited content becomes the version, original proposal retained), reject, request revision. Required fields per proposal: original, proposed, rationale, evidence, affected artifacts, agent identity, model+version, requesting user, assigned reviewer, decision, comments, timestamps, version info.

Sensitive actions that always require approval: changes to approved requirements, architecture baseline updates, important code changes/merges, approved test baseline changes, methodology changes, production deployment, project-configured items.

Apply algorithm: see SYSTEM_ARCHITECTURE §7. Concurrency: optimistic (`row_version` + `base_version`); conflicts return 409 and mark proposal STALE.

## 5. Automatic phase handoff

On event (artifact approved, task completion, gate passed), the engine evaluates each READY-candidate stage:

1. Required artifacts exist. 2. Required approvals complete. 3. Dependencies satisfied. 4. Entry criteria true.
If all pass: set stage READY→IN_PROGRESS (per config: auto-start or await manager click), record history, notify responsible members, expose approved upstream artifacts in the workspace, enqueue configured agents (proposal-only), and route any generated proposals to approval.
If not: stage stays NOT_READY; the readiness dashboard lists missing items; if a hard blocker, mark BLOCKED and notify.

**Handoff never grants unrestricted modification**: approvals remain mandatory for important changes, baselines, merges and production deployments.

Reference scenario (designer → developer → tester) is the integration test for Phases 3–6: requirements approved → architecture proposal approved → design approved → developer views approved context → coding proposals approved before merge → tester views evidence → test baseline approved → security review → DevOps release proposal → authorized deploy approval.

## 6. Change impact

Edges: `artifact_relationships` types `derives_from`, `implements`, `verifies`, `depends_on`, `documents`, `references`; chain Requirement → Epic → Story → Task → Design → Code ref → Test case → Defect → Release.
On approved-version publish:
1. Collect direct and transitive downstream artifacts (depth-limited recursive CTE).
2. Group by SDLC phase and owner.
3. Build impact report (what, why, evidence, confidence, old vs proposed).
4. Notify owners.
5. Ask relevant agents for **proposals** (never direct edits).
6. Route proposals through approval; apply approved ones; update relationships; audit.

Example (Bookstore return window 7→14 days): requirement REQ "Returns within 7 days" changes → stories, tasks, UI copy, return API/validation, DB field defaults, code refs, test cases, user docs, release readiness are flagged; each gets a proposal pending approval.

## 7. Notifications

Triggers: artifact created/submitted/approved/rejected, new approved version, downstream phase ready, dependency or upstream change, impact analysis result, task assigned, agent proposal created, workflow blocked. Recipients derived from owner, assignees, reviewers, role responsibilities. Content never includes secrets or restricted artifact content beyond title/type for users lacking view rights.
