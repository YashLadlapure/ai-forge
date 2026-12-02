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
