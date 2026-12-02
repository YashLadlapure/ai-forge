# AI-FORGE — Roles and Permission Matrix

Model: RBAC (org role + project role) + project-level membership + optional artifact-level grants. Authorization is checked **server-side** on every operation. Shared visibility never implies edit rights.

## 1. Permission verbs

| Code | Verb |
|---|---|
| V | View |
| C | Create |
| E | Edit (drafts the user owns or is assigned) |
| S | Submit for review |
| A | Approve |
| R | Reject / request revision |
| X | Execute sensitive actions (deploy, merge, run agents, change methodology) |
| M | Manage project access |

## 2. Roles

**Organization roles:** `org_admin`, `org_member`. Org admin manages org users and settings, sees org-wide audit log; it does **not** automatically see every project's artifacts unless also a project member (least privilege; admin can add themselves, which is audited).

**Project roles:** `project_manager`, `business_analyst` (also Requirements Engineer), `architect`, `designer`, `developer` (frontend/backend/full-stack), `qa_engineer`, `security_engineer`, `devops_engineer`, `data_ml_engineer`, `viewer`. A member may hold several project roles.

## 3. Project permission matrix (by artifact family)

Legend: `-` none. Approve (A) applies only to proposals the user is **assigned as reviewer** for and never to their own submissions.

| Artifact family | PM | BA | Architect | Designer | Developer | QA | Security | DevOps | Data/ML | Viewer |
|---|---|---|---|---|---|---|---|---|---|---|
| Objectives & scope | VCESARM | VCE S | V | V | V | V | V | V | V | V |
| Requirements / stories | VCESAR | VCESAR* | V + comment | V + comment | V + comment | V + comment | V | V | V | V |
| Epics, tasks, sprints | VCESAR M | VCE | VCE | VCE (own) | VCE (own) | VCE (own) | VCE (own) | VCE (own) | VCE (own) | V |
| Architecture & API design | VA R | V | VCESAR | V | V | V | V + comment | V | V | V |
| UI/UX designs | VAR | V | V | VCES | V | V | V | V | V | V |
| Code references / PRs | V | V | V | V | VCES (X: merge via approval) | V | V | V | V | V |
| Test plans / cases / reports | V | V | V | V | V | VCESAR* | V | V | V | V |
| Defects | VC E | VC | VC | VC | VCE | VCE | VC | VC | VC | V |
| Security reports / findings | V | - | V | - | V (own fixes) | V | VCESAR* | V | V | - |
| Releases / deployments | VAR | V | V | V | V | V | V | VCES | V | V |
| ML models / predictions | V | V | V | - | V | V | V | V | VCES | V |
| Documents | VCE | VCE | VCE | VCE | VCE | VCE | VCE | VCE | VCE | V |
| Approvals queue | own reviewer items | own | own | own | own | own | own | own | own | - |
| Project members & access | M | - | - | - | - | - | - | - | - | - |
| Methodology / workflow config | X | - | V | - | - | - | - | - | - | V |
| Agent execution | X | X (req.) | X (arch.) | - | X (coding) | X (test) | X (sec.) | X (devops) | X (ml) | - |
| Production deployment approval | A (designated reviewer) | - | - | - | - | - | - | A (designated reviewer; X to run after approval) | - | - |

`*` = approve/reject limited to artifacts of that role's own family AND not self-authored. Four-eyes rule: **author ≠ approver** on every approval.

Default policy (from master spec §7.2):
1. Project members can view approved artifacts relevant to their work.
2. Contributors edit only drafts they own/are assigned.
3. Changes to an APPROVED artifact create a proposed revision; the approved version stays intact.
4. Only designated reviewers approve/reject.
5. PM and designated admins manage responsibilities and access.
6. Credentials and integration secrets have separate restrictions (never exposed in UI, logs, notifications, RAG).

## 4. Artifact-level overrides

`artifact_permissions` (built in Phase 3): per-artifact rules for a user or role on two actions, `view` and `edit`. A deny always wins. If any allow rule exists for an action, only the listed users and roles get it. Project managers and the artifact owner are never locked out. An artifact a user may not view returns 404 and is hidden from relationship lists. Project-level checks run first, then the overrides.

Phase 3 verbs: `work.edit`, `sprint.manage`, `workflow.manage`, `artifact.edit`, `artifact.approve`. The project manager has all; other non-viewer roles have `work.edit` and `artifact.edit`; viewers have view only. Approval rules: rejection and request-revision need comments, and a user cannot approve their own submission when another project manager exists.

## 5. Organization-level matrix

| Capability | org_admin | org_member |
|---|---|---|
| Invite/remove users, assign org roles | Yes | No |
| Create project | Yes | Yes (configurable; default yes, becomes its PM) |
| View org dashboard | All **projects they are members of** | Same |
| Org settings, model/provider configuration, secrets metadata | Yes | No |
| Org audit log | Yes | No |
| Own profile, notifications | Yes | Yes |

## 6. AI agent authority

Agents have **no standing authority**. A run executes with the invoking user's permissions and may only: read artifacts that user can read, create proposals/drafts, write run history. Agents cannot approve, merge, deploy, change permissions, or read outside the project. Approval of agent proposals requires a human reviewer with the matching approve permission.

Phase 4 implementation: an agent run executes as the requesting user (same project membership, same artifact view/edit rules). A role may run an agent only if it is in that agent's allowed roles (project managers may run all); viewers cannot run any. An agent reads only artifacts the requester can view, and its only write is a draft artifact that goes through the normal approval gate. Run history and output are visible to the requester and project managers only. Model registration is limited to organization admins.

Phase 5 implementation: project memory search returns only passages from artifacts the caller may view, filtered in the query itself; by default only approved versions. Reindexing and retrieval evaluation are project-manager actions. Document import is a normal artifact create and needs a role that may create artifacts. Registering or changing a fine-tuned model version is limited to organization admins. An agent's memory context is retrieved as the requester.

Phase 6 implementation: allowed roles per new agent: coding (developer, architect, data/ML engineer), testing (QA engineer, developer, business analyst), security (security engineer, architect, developer, DevOps engineer), documentation (developer, business analyst, architect, designer, QA engineer, DevOps engineer), DevOps (DevOps engineer, developer, architect), monitoring (architect, DevOps engineer, business analyst); project managers may run all. Engineering metrics, change impact and predictions are visible to every project member, with artifact figures and impact limited to artifacts the caller may view and agent-run figures limited to the caller's own runs unless they manage the project.

## 7. Cross-team scenarios (checked by tests in later phases)

- Designer submits UI design → reviewer approves → Developer/QA/Security/DevOps can **view** it; none can edit it.
- Developer cannot edit another contributor's approved baseline; must create a revision proposal.
- QA sees approved requirements, designs, code references and CI evidence for their project only.
- A user in Project A cannot see anything in Project B unless a member there; retrieval for agents applies the same filter.

## 8. Phase 7 additions
- `SECURITY_MANAGE`: project manager, security engineer and DevOps engineer. Required to list or triage findings and to run scans. Others receive 403, and the quality summary hides security counts from them.
- Scans read only artifacts and work items the person running them may view.
- GitHub token: set and removed by organization admins only. Repository links are created and removed by people who can edit the project. Webhook calls are authenticated by signature, not by user.

## 9. Phase 8 additions
- `DEPLOY_RECORD`: project manager and DevOps engineer may record deployments. Every project member can read deployments and delivery health.
- Organization analytics cover only projects the caller belongs to. The model comparison is for organization admins.

