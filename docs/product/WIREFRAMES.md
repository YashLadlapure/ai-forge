# AI-FORGE — UI Wireframes, Navigation and Interactions

Low-fidelity text wireframes. Layout intent only; visual design (Tailwind tokens, components) is done in Phase 2. Every control listed must perform its action against real backend data when built. Common to all screens: loading skeleton, empty state with call-to-action, error state with retry, permission-aware controls (hidden/disabled with tooltip when not allowed), responsive collapse (sidebar → drawer, tables → cards under 768px), keyboard focus order, labels for accessibility.

## 1. Global shell and navigation

```
┌──────────────────────────────────────────────────────────────────────────┐
│ ☰ AI-FORGE   [Project switcher ▾]   [ Search… (Ctrl+K) ]   🔔3  (Avatar ▾)│
├───────────────┬──────────────────────────────────────────────────────────┤
│ Dashboard     │  Page title                      [primary action]        │
│ Projects      │  ───────────────────────────────────────────────────     │
│ My Tasks      │  Filters/search bar                                       │
│ Approvals (4) │  Content                                                  │
│ AI Agents     │                                                           │
│ Team          │                                                           │
│ Analytics     │                                                           │
│ Notifications │                                                           │
│ Settings      │                                                           │
└───────────────┴──────────────────────────────────────────────────────────┘
```
**Global nav:** Dashboard · Projects · My Tasks · Approval Center · AI Agent Center · Team & Resources · Analytics · Notifications · Settings.
**Project nav** (secondary sidebar when inside a project; section list from spec §3.2):
Overview · Objectives & Scope · Requirements · Backlog & Tasks (Backlog, Board, Epics, Stories) · Sprint Planning · Architecture & Design · Development & GitHub · Testing & QA · Security · DevOps & Releases · Analytics & ML · Documents (Shared Library) · AI Agents · Approvals · Activity.
Sections not used by the selected methodology (e.g. Sprint Planning in Waterfall) are replaced by the methodology's equivalent (e.g. Phase Gates).
Breadcrumb: `Projects › Bookstore › Requirements › REQ-12`.

## 2. Auth screens

**W-01 Login**
```
        ┌──────── AI-FORGE ────────┐
        │ Email    [______________]│
        │ Password [______________]│ (show/hide)
        │ [ Sign in ]              │
        │ Forgot password?  Create account│
        │ error banner area        │
        └──────────────────────────┘
```
**W-02 Registration:** name, email, password (strength meter), organization name → creates org (or "Join with invite code" tab). **W-03 Password recovery:** email → confirmation message (always same text) → reset form with new password.

## 3. Organization dashboard (W-04)

```
┌ KPI row: Total 12 │ Active 8 │ Completed 2 │ Delayed 1 │ At risk 2 ┐   (clickable → filtered Projects)
├ Project health (table: name, methodology, health ●, progress bar, next milestone, PM) ┤
├ Timelines/Milestones (Gantt-lite)   │ Team capacity & workload (bar chart)           │
├ Critical risks & blockers (list)    │ Quality: coverage %, open defects, trend       │
├ Pending approvals (top 5 → Approval Center) │ AI agent activity (runs, failures)     │
├ Engineering intelligence metrics (cycle time, throughput)  │ Recent activity feed    │
└ Notifications preview ┘
```
Each widget shows "No data yet" when empty; ML-derived widgets show "Model not trained" rather than numbers. Date-range filter and "my projects only" toggle.

## 4. Projects

**W-05 Project listing:** search, filters (status, health, methodology, mine), sort, pagination, table/cards toggle, `[+ New project]` (if allowed). Row click → project overview.
**W-06 Project creation (stepper):** 1 Basics (name, key, description, dates) → 2 Objectives & scope → 3 Methodology (cards for 7 templates with stage preview) → 4 Team (add members + project roles) → 5 Review & create. Validation per step; Back/Next/Cancel(confirm).

## 5. Project workspace screens

**W-07 Overview:** header (name, status, health, methodology badge, stage), current SDLC stage tracker (chevron stepper), progress by phase, upcoming milestones, risks/blockers, sprint snapshot (or phase gate), recent activity, my work, pending approvals for me, quick links.

**W-08 Objectives & Scope:** editable sections (Objectives list, In-scope, Out-of-scope, Assumptions, Constraints); each save creates an artifact version; status chip (Draft/Approved); `[Submit for review]`, version history link.

**W-09 Requirements:** table (ID, title, type, priority, status, linked stories, coverage) with filters/tabs (Business/Functional/Non-functional); `[+ Requirement]`, `[Analyze with Requirements Agent]`; detail drawer: description, acceptance criteria, trace links (stories, tests), comments, version history, agent findings (ambiguity/conflicts) with `Create proposal`.

**W-10 User stories & backlog:** drag-ranked list grouped by epic; story row: ID, title, points, assignee, status, requirement link; bulk actions (assign, move to sprint); `[Generate stories]` (agent) results appear as proposals.

**W-11 Tasks & Kanban:**
```
 Backlog │ To Do │ In Progress │ In Review │ Done      ← columns from workflow definition
 [card: TASK-31 title • assignee • points • ⚠ blocked]  drag between columns (transition rules enforced)
```
Filters (assignee, epic, label, sprint), card drawer (subtasks, dependencies, comments, git links, history).

**W-12 Sprint planning (Scrum/Hybrid):** left: backlog; right: sprint (capacity bar, committed points); `[Start sprint]`, `[Complete sprint]`, agent `[Suggest plan]` → proposal. Other methodologies: Phase Gates view with entry/exit checklist and `[Request gate review]`.

**W-13 Architecture & Design:** tabs: Architecture (docs, diagrams viewer/React Flow), Database (ER/schema), API specs, UI/UX designs (gallery), Decisions (ADR list). Each item shows lifecycle status; Approved baseline badge; `[Propose revision]` (not direct edit); `[Ask Architecture Agent]`.

**W-14 Development & GitHub:** connected repo card, branches table, PR list (status, checks, linked tasks), commits linked to tasks, CI status, `[Connect repository]`, `[Ask Coding Agent]` (proposal, not push). Merge action routes to approval.

**W-15 Testing & QA:** tabs: Test plans, Cases (traceability to requirement), Executions (pass/fail trend), Defects (board/list), Coverage gaps; `[Generate test cases]` (agent→proposal); coverage metrics shown only when data exists.

**W-16 Security:** findings table (severity, status, source), scan history, dependency/secret/container scan summaries, `[Run security review]` (agent), report viewer, remediation tasks link.

**W-17 DevOps & Releases:** release list, release readiness checklist (required artifacts/approvals/tests/security), deployment history, environments, `[Prepare release proposal]`, `[Request deployment approval]`, rollback plan viewer.

**W-18 Analytics & ML:** project metrics (velocity, cycle time, burndown), ML panels: Effort estimate, Risk assessment, Defect prediction — each with state chip (Not trained / Trained v1 + evaluation metrics link); model comparison link.

**W-19 Documents / Shared artifact library:**
```
 [Search…] [Type ▾][Phase ▾][Status ▾][Owner ▾]         [Upload]  [New document]
 Title | Type | Phase | Owner | Version | Status ● | Updated | ⋯
```
Role-aware visibility; status-first filter "Approved only" default for non-owners; preview pane; upload with type/size validation; indexing status for RAG.

**W-20 Artifact viewer + Version history + Proposed vs Approved:**
```
 Title  [APPROVED v4]   [Propose revision] [History] [Impact] [Comments]
 ┌ Content viewer ──────────────────────┐ ┌ Side: metadata, owner, contributors, related, dependencies ┐
 Version history tab: v4 approved (Ana, date) · v3 superseded · v5 rejected …  [Compare]
 Compare tab: left Approved vs right Proposed with highlighted diff; affected downstream list
```

**W-21 AI Agents (project):** agent cards (9) with status, last run, `[Run]` (opens task form: choose inputs, model preference), run history table (agent, status, model/version, duration, tokens, cost or "n/a"), run detail (input, output, provenance, resulting proposals).

**W-22 Approvals (project) / Approval Center (global):**
```
 Tabs: Assigned to me | Submitted by me | All   Filters: status, type, agent
 Row: [PENDING] "Update REQ-7 return window" • Requirements Agent • gpt-… • reviewer Ana • 2h
 Detail: Original | Proposed | Diff • Rationale • Evidence/sources • Affected artifacts • Model & version
         [Approve] [Edit & approve] [Request revision] [Reject]  (comment required for reject/revision)
```
Stale proposals show banner "Source changed — re-run proposal".

**W-23 Activity timeline:** chronological cross-team feed (created, submitted, approved, rejected, new version, phase ready), filter by actor/type/date; entries link to artifacts; no secrets.

**W-24 Workflow readiness:**
```
 Stage chain: Requirements ✔ → Architecture ● (in progress) → Development ○ not ready → …
 Selected stage: Entry criteria ✔/✖ list • Required artifacts • Approvals pending • Blocking items • [Start stage] (if manual)
```

**W-25 Change impact visualization:** React Flow graph: selected changed artifact center; downstream nodes colored by phase/status; side panel lists impacted items with confidence and evidence, buttons `[Request proposals]` (agents) and `[Notify owners]`; each created proposal links to approvals.

## 6. Global screens

**W-26 My Tasks:** assigned tasks grouped by project/status, due dates, quick status change. **W-27 Team & Resources:** members, roles, workload bars, capacity, allocation across projects (org admin/PM view). **W-28 AI Agent Center:** org-level agent registry, model availability (OpenAI/Ollama/Custom: green/red health), usage and failure summary, model comparison (Phase 8). **W-29 Analytics:** org analytics (health, utilization, quality, security, agent performance). **W-30 Notifications:** list, filters (unread/type), mark read, deep links. **W-31 Settings:** Profile & password/MFA, Organization (admin), Members & roles, Model providers (no secret display; "configured ✔" only), Integrations (GitHub), Notification preferences, Audit log (admin).

## 7. Key interaction flows

1. **Create project → first requirements:** W-06 → W-07 → W-09 add requirement → `Submit` → reviewer sees item in W-22 → approve → notifications + W-23 entry.
2. **Agent proposal:** W-09 `Analyze` → job toast with progress → results in W-22 as PENDING → reviewer approves → artifact new version → readiness (W-24) updates → downstream notified.
3. **Revise approved artifact:** W-20 `Propose revision` → draft revision → submit → compare view → approval → old version SUPERSEDED.
4. **Impact:** upstream version published → W-25 shows affected nodes → proposals created → W-22.
5. **Handoff:** Architecture approved → W-24 shows Development READY → notified developers see approved context in W-19/W-13.
6. **Deployment:** W-17 request → approval by designated reviewer → run → deployment record + audit.

## 8. Coverage check against spec §23 Step 3

Login/registration W-01/02 · Org dashboard W-04 · Project listing W-05 · Creation W-06 · Overview W-07 · Objectives W-08 · Requirements W-09 · Stories/backlog W-10 · Tasks/Kanban W-11 · Sprint W-12 · Architecture W-13 · Development/GitHub W-14 · Testing W-15 · Security W-16 · DevOps W-17 · Analytics/ML W-18 · Documents W-19 · AI agents W-21 · Approval center W-22 · Shared library W-19 · Version history W-20 · Activity W-23 · Workflow readiness W-24 · Change impact W-25 · Notifications W-30 · Settings W-31 (+ epics via W-10 filter, password recovery W-03).
