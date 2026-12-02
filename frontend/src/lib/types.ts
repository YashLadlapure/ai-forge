export interface OrgBrief {
  id: string;
  name: string;
  role: "org_admin" | "org_member";
}

export interface SessionUser {
  id: string;
  email: string;
  display_name: string;
  org: OrgBrief;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: SessionUser;
}

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

export type ProjectStatus = "planning" | "active" | "on_hold" | "completed" | "archived";
export type ProjectHealth = "unknown" | "on_track" | "at_risk" | "off_track";

export interface Project {
  id: string;
  key: string;
  name: string;
  description: string;
  objectives: string;
  scope: string;
  status: ProjectStatus;
  health: ProjectHealth;
  methodology: string;
  start_date: string | null;
  target_date: string | null;
  is_delayed: boolean;
  row_version: number;
  member_count: number;
  created_at: string;
  updated_at: string;
  my_roles: string[];
  capabilities: { can_edit: boolean; can_manage_members: boolean };
}

export interface ProjectMember {
  user_id: string;
  email: string;
  display_name: string;
  roles: string[];
}

export interface Methodology {
  key: string;
  name: string;
  description: string;
}

export interface Activity {
  id: string;
  project_id: string | null;
  actor_name: string | null;
  verb: string;
  summary: string;
  created_at: string;
}

export interface Dashboard {
  counts: { total: number; active: number; completed: number; delayed: number; at_risk: number };
  projects: {
    id: string;
    key: string;
    name: string;
    status: ProjectStatus;
    health: ProjectHealth;
    methodology: string;
    target_date: string | null;
    is_delayed: boolean;
  }[];
  recent_activity: Activity[];
  unread_notifications: number;
  unavailable: { widget: string; reason: string }[];
}

export interface Notification {
  id: string;
  type: string;
  title: string;
  body: string;
  entity_type: string | null;
  entity_id: string | null;
  read: boolean;
  created_at: string;
}

export interface OrgMember {
  user_id: string;
  email: string;
  display_name: string;
  org_role: "org_admin" | "org_member";
  is_active: boolean;
}

export interface Invite {
  id: string;
  email: string;
  org_role: string;
  expires_at: string;
  invite_token: string;
}

export interface AuditEntry {
  id: string;
  actor_id: string | null;
  actor_name: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  ip: string | null;
  request_id: string | null;
  created_at: string;
}

export const PROJECT_ROLES = [
  "project_manager",
  "business_analyst",
  "architect",
  "designer",
  "developer",
  "qa_engineer",
  "security_engineer",
  "devops_engineer",
  "data_ml_engineer",
  "viewer",
] as const;

export const ITEM_TYPES = ["requirement", "epic", "story", "task", "subtask", "bug"] as const;
export const PRIORITIES = ["low", "medium", "high", "critical"] as const;
export const REQUIREMENT_KINDS = ["business", "functional", "non_functional"] as const;
export const REQUIREMENT_STATUSES = ["proposed", "approved", "implemented", "rejected"] as const;
export const ARTIFACT_TYPES = [
  "vision",
  "prd",
  "srs",
  "architecture",
  "design",
  "test_plan",
  "test_report",
  "risk_register",
  "release_plan",
  "retrospective",
  "code_proposal",
  "security_report",
  "documentation",
  "devops_plan",
  "health_report",
  "other",
] as const;

export interface WorkItem {
  id: string;
  key: string;
  number: number;
  type: string;
  title: string;
  description: string;
  acceptance_criteria: string;
  requirement_kind: string | null;
  parent_id: string | null;
  parent_key: string | null;
  status: string;
  priority: string;
  assignee_id: string | null;
  assignee_name: string | null;
  reporter_id: string;
  reporter_name: string | null;
  story_points: number | null;
  sprint_id: string | null;
  milestone_id: string | null;
  due_date: string | null;
  labels: string[];
  rank: number;
  row_version: number;
  blocked_by_open: number;
  created_at: string;
  updated_at: string;
}

export interface Link {
  id: string;
  kind: string;
  direction: "outgoing" | "incoming";
  other_id: string;
  other_key: string;
  other_title: string;
  other_status: string;
}

export interface CommentT {
  id: string;
  author_id: string;
  author_name: string;
  body: string;
  created_at: string;
}

export interface Sprint {
  id: string;
  name: string;
  goal: string;
  status: "planned" | "active" | "completed";
  start_date: string | null;
  end_date: string | null;
  item_count: number;
  done_count: number;
  points_total: number;
  points_done: number;
}

export interface Milestone {
  id: string;
  name: string;
  description: string;
  due_date: string;
  status: "open" | "reached" | "missed";
  is_overdue: boolean;
  item_count: number;
  done_count: number;
}

export interface Board {
  columns: { key: string; name: string; items: WorkItem[] }[];
  sprint_id: string | null;
  sprint_name: string | null;
  uses_sprints: boolean;
}

export interface Stage {
  id: string;
  key: string;
  name: string;
  position: number;
  status: "pending" | "active" | "completed";
  owner_roles: string[];
  required_artifact_types: string[];
  approval_required: boolean;
  readiness: { label: string; met: boolean; detail: string }[];
  ready: boolean;
}

export interface Workflow {
  methodology: string;
  uses_sprints: boolean;
  columns: { key: string; name: string }[];
  stages: Stage[];
  can_manage: boolean;
}

export interface WorkflowEvent {
  id: string;
  stage_key: string;
  stage_name: string;
  actor_name: string;
  from_status: string;
  to_status: string;
  note: string;
  created_at: string;
}

export interface Artifact {
  id: string;
  type: string;
  title: string;
  stage_key: string | null;
  status: "draft" | "in_review" | "approved" | "rejected" | "archived";
  owner_id: string;
  owner_name: string;
  current_version: number;
  approved_version: number | null;
  row_version: number;
  updated_at: string;
  created_at: string;
  can_edit: boolean;
  content: string | null;
}

export interface Version {
  number: number;
  change_note: string;
  author_name: string;
  created_at: string;
  content: string | null;
}

export interface Diff {
  from_version: number;
  to_version: number;
  diff: string;
  added: number;
  removed: number;
}

export interface ArtifactRel {
  id: string;
  kind: string;
  direction: "outgoing" | "incoming";
  other_id: string;
  other_title: string;
  other_type: string;
  other_status: string;
}

export interface PermissionRule {
  subject_type: "user" | "role";
  subject: string;
  action: "view" | "edit";
  effect: "allow" | "deny";
}

export interface Approval {
  id: string;
  project_id: string;
  project_key: string;
  artifact_id: string;
  artifact_title: string;
  artifact_type: string;
  version_number: number;
  status: "pending" | "approved" | "rejected" | "revision_requested";
  requested_by_name: string;
  decided_by_name: string | null;
  decided_at: string | null;
  comments: string;
  created_at: string;
  is_current: boolean;
}

export interface Overview {
  work_by_status: Record<string, number>;
  work_by_type: Record<string, number>;
  open_items: number;
  done_items: number;
  unassigned_open: number;
  blocked_items: number;
  overdue_items: number;
  workload: { user_id: string; name: string; open: number; done: number }[];
  active_sprint: Sprint | null;
  milestones: Milestone[];
  artifacts_by_status: Record<string, number>;
  pending_approvals: number;
  current_stage: string | null;
  stage_ready: boolean;
}

export interface AgentInfo {
  key: string;
  name: string;
  description: string;
  artifact_type: string;
  input_types: string[];
  allowed_roles: string[];
  can_run: boolean;
}

export interface ModelCall {
  provider: string;
  model: string;
  status: "ok" | "error" | "invalid_output";
  error: string | null;
  tokens_in: number | null;
  tokens_out: number | null;
  latency_ms: number;
  created_at: string;
}

export interface AgentRun {
  id: string;
  agent_key: string;
  agent_name: string;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  task: string;
  feedback: string;
  requested_by: string;
  requested_by_name: string;
  input_artifact_ids: string[];
  target_artifact_id: string | null;
  error: string | null;
  provider: string | null;
  model: string | null;
  prompt_version: string | null;
  tokens_in: number | null;
  tokens_out: number | null;
  latency_ms: number | null;
  result_artifact_id: string | null;
  result_version: number | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  output: Record<string, unknown> | null;
  calls: ModelCall[] | null;
  use_memory: boolean;
  context_refs: { artifact_id: string; title: string; version: number; heading: string; score: number }[] | null;
}

export interface AiModel {
  id: string;
  provider: string;
  model: string;
  label: string;
  enabled: boolean;
  is_default: boolean;
  temperature: number;
}

export interface ProviderInfo {
  name: string;
  configured: boolean;
  available: boolean;
  detail: string;
  models: string[];
}

export interface Provenance {
  run_id: string;
  agent_name: string;
  version_number: number | null;
  provider: string | null;
  model: string | null;
  prompt_version: string | null;
  requested_by_name: string;
  created_at: string;
}

export interface MemoryStatus {
  embed_model: string;
  indexed_documents: number;
  chunks: number;
  pending_documents: number;
  last_indexed_at: string | null;
}

export interface MemoryHit {
  artifact_id: string;
  artifact_title: string;
  artifact_type: string;
  artifact_status: string;
  version: number;
  heading: string;
  text: string;
  score: number;
}

export interface RagEval {
  id: string;
  k: number;
  approved_only: boolean;
  embed_model: string;
  case_count: number;
  recall_at_k: number;
  mrr: number;
  created_at: string;
  cases: { question: string; expected_artifact_ids: string[]; retrieved_artifact_ids: string[]; recall: number; reciprocal_rank: number }[];
}

export interface ModelVersion {
  id: string;
  name: string;
  version: string;
  base_model: string;
  license: string;
  status: "registered" | "candidate" | "promoted" | "retired";
  eval_metrics: Record<string, unknown> | null;
  artifact_uri: string;
  notes: string;
  created_at: string;
}

export interface EngineeringMetrics {
  open_items: number;
  done_items: number;
  open_bugs: number;
  total_bugs: number;
  open_by_status: Record<string, number>;
  cycle_time: { completed_items: number; median_days: number | null; p85_days: number | null; note: string };
  velocity: { sprint: string; status: string; items: number; done_items: number; points: number; done_points: number }[];
  at_risk: { item_id: string; key: string; title: string; status: string; signals: string[] }[];
  approvals: { pending: number; decided: number; median_decision_hours: number | null; oldest_pending_days: number | null };
  agents: { runs_30d: number; succeeded: number; failed: number; scope: "project" | "own" };
  artifacts_by_status: Record<string, number>;
}

export interface ImpactNode {
  entity: "work_item" | "artifact";
  id: string;
  title: string;
  key: string | null;
  status: string;
  relation: string;
  depth: number;
  needs_review: boolean;
}

export interface ImpactOut { root_title: string; nodes: ImpactNode[]; note: string }

export interface PredictionT {
  kind: "effort" | "defect" | "late";
  available: boolean;
  reliable: boolean;
  value: number | null;
  display: string;
  metric: string;
  model_error: number | null;
  baseline_error: number | null;
  examples: number;
  reason: string;
  neighbours: { key: string; title: string; outcome: string; similarity: number }[];
}

export interface QualitySummary {
  requirements: number;
  covered_requirements: number;
  uncovered: { id: string; key: string; title: string }[];
  active_cases: number;
  by_result: Record<string, number>;
  pass_rate: number | null;
  open_bugs: number;
  failing_ci_links: number;
  security: { open_by_severity: Record<string, number>; open_total: number } | null;
}

export interface TestCaseT {
  id: string;
  title: string;
  kind: string;
  requirement_id: string | null;
  requirement_key: string | null;
  preconditions: string;
  steps: string[];
  expected: string;
  status: string;
  source: string;
  latest_result: string;
  last_executed_at: string | null;
  created_at: string;
}

export interface ExecutionT { id: string; result: string; notes: string; build_ref: string; bug_id: string | null; executed_by_name: string | null; created_at: string }

export interface FindingT {
  id: string;
  source: string;
  severity: string;
  title: string;
  location: string;
  detail: string;
  status: string;
  status_note: string;
  created_at: string;
}

export interface ScanResultT { scanned: number; new: number; reopened: number; existing: number; skipped: number; note: string }

export interface GithubConn { connected: boolean; account_login: string | null; connected_at: string | null }

export interface RepoLink {
  id: string;
  repo_full_name: string;
  default_branch: string;
  url: string;
  created_at: string;
  webhook_secret: string | null;
  webhook_url: string | null;
}

export interface GitLinkT { id: string; repo_full_name: string; kind: string; ref: string; title: string; url: string; state: string; ci_state: string; source: string; updated_at: string }

export interface WeekPoint { week: string; created: number; completed: number; passed: number; failed: number }
export interface EnvironmentState { environment: string; last_status: string | null; last_version: string | null; last_deployed_at: string | null; last_good_version: string | null; healthy: boolean | null }
export interface DeploymentSummary { days: number; total: number; per_week: number; failed: number; change_failure_rate: number | null; mean_time_to_restore_hours: number | null; restores_measured: number; environments: EnvironmentState[] }
export interface DeploymentT { id: string; environment: string; version: string; status: string; git_ref: string; notes: string; deployed_at: string; created_by_name: string | null }
export interface AgentUsage { agent_key: string; runs: number; succeeded: number; failed: number; approved: number; rejected: number; approval_rate: number | null }
export interface SeverityCount { severity: string; open: number }
export interface MlStatus { kind: string; examples: number; available: boolean; reliable: boolean; model_error: number | null; baseline_error: number | null; reason: string }
export interface ProjectAnalytics { weeks: WeekPoint[]; totals: Record<string, number>; pass_rate: number | null; agents: AgentUsage[]; security: SeverityCount[] | null; ml: MlStatus[]; deployments: DeploymentSummary }
export interface OrgAnalytics { days: number; projects_by_status: Record<string, number>; projects_by_health: Record<string, number>; weeks: WeekPoint[]; agent_runs: Record<string, number>; test_executions: Record<string, number>; pass_rate: number | null; security_open: SeverityCount[]; security_projects_covered: number; deployments: DeploymentSummary }
export interface ModelStats { provider: string; model: string; calls: number; ok: number; errors: number; invalid_output: number; error_rate: number; avg_latency_ms: number | null; p95_latency_ms: number | null; tokens_in: number; tokens_out: number; runs_succeeded: number; approved: number; rejected: number; approval_rate: number | null }
export interface ModelComparison { days: number; models: ModelStats[]; versions: { name: string; version: string; base_model: string; status: string; eval_metrics: Record<string, unknown> | null }[]; note: string }
