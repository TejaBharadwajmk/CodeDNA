export type WorkspaceRole = "OWNER" | "ADMIN" | "DEVELOPER" | "VIEWER";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
  created_at: string;
}

export interface WorkspaceSummary {
  id: string;
  name: string;
  slug: string;
  role: WorkspaceRole | string;
  owner_user_id: string;
  created_at: string;
}

export interface AuthSessionResponse {
  user: UserProfile;
  active_workspace_id: string | null;
  workspaces: WorkspaceSummary[];
  csrf_token: string;
}

export interface WorkspaceMember {
  membership_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: WorkspaceRole | string;
  created_at: string;
}

export type ScopeName =
  | "notes:read"
  | "notes:write"
  | "db:read"
  | "http:fetch"
  | "gmail:read";

export const SUPPORTED_SCOPES: ScopeName[] = [
  "notes:read",
  "notes:write",
  "db:read",
  "http:fetch",
  "gmail:read",
];

export interface HealthResponse {
  status: string;
  service: string;
}

export interface AgentTask {
  task_id: string;
  workspace_id?: string | null;
  name: string;
  description?: string | null;
  scopes: ScopeName[];
  created_at: string;
  is_revoked: boolean;
  expires_at?: string | null;
  rotated_at?: string | null;
  last_used_at?: string | null;
  execution_count?: number;
}

export interface RotateTaskResponse {
  task_id: string;
  access_token: string;
  expires_at?: string | null;
}

export interface AgentTaskCreated {
  task_id: string;
  name: string;
  access_token: string;
  scopes: ScopeName[];
}

export interface RevokeTaskResponse {
  task_id: string;
  status: "REVOKED" | "ALREADY_REVOKED";
  message: string;
}

export interface ToolDefinition {
  name: string;
  required_scope: ScopeName;
  description: string;
}

export type PolicyDecision = "ALLOW" | "DENY" | "REQUIRE_APPROVAL";

export interface PolicyConditions {
  argument_equals?: Record<string, unknown>;
  argument_contains?: Record<string, string>;
  argument_regex?: Record<string, string>;
  allowed_domains?: string[];
  blocked_domains?: string[];
  max_length?: Record<string, number>;
}

export interface PolicyRecord {
  id: string;
  name: string;
  task_id: string;
  tool_name: string;
  decision: PolicyDecision;
  enabled: boolean;
  priority: number;
  reason: string;
  conditions: PolicyConditions;
  created_at: string;
  updated_at: string;
}

export interface PolicyCreateInput {
  name: string;
  task_id: string;
  tool_name: string;
  decision: PolicyDecision;
  enabled: boolean;
  priority: number;
  reason: string;
  conditions: PolicyConditions;
}

export interface PolicyUpdateInput {
  name?: string;
  task_id?: string;
  tool_name?: string;
  decision?: PolicyDecision;
  enabled?: boolean;
  priority?: number;
  reason?: string;
  conditions?: PolicyConditions;
}

export type ApprovalStatus =
  | "PENDING"
  | "APPROVED"
  | "REJECTED"
  | "EXPIRED"
  | "CONSUMED";

export interface ApprovalRecord {
  id: string;
  task_id: string;
  tool_name: string;
  arguments_hash: string;
  arguments_preview: Record<string, unknown>;
  policy_id: string | null;
  reason: string;
  status: ApprovalStatus;
  created_at: string;
  expires_at: string;
  decided_at: string | null;
  decided_by: string | null;
  decision_note: string | null;
  used_at: string | null;
}

export type AuditDecision = "ALLOW" | "BLOCK" | "PENDING_APPROVAL";

export interface AuditLogEntry {
  id: number;
  task_id: string | null;
  tool_name: string;
  decision: AuditDecision | string;
  reason: string;
  policy_id: string | null;
  approval_id: string | null;
  arguments_preview: Record<string, unknown> | string | null;
  created_at: string;
}

export interface AuditLogFilters {
  limit?: number;
  task_id?: string;
  decision?: string;
  tool_name?: string;
  search?: string;
  date_from?: string;
  date_to?: string;
}
