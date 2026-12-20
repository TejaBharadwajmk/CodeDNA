import { apiRequest, type ApiClientConfig } from "./api";
import type {
  WorkspaceMember,
  WorkspaceRole,
  WorkspaceSummary,
} from "../types/api";

export async function createWorkspace(
  config: ApiClientConfig,
  name: string,
): Promise<WorkspaceSummary> {
  return apiRequest<WorkspaceSummary>(config, "/workspaces", {
    method: "POST",
    body: { name },
  });
}

export async function switchWorkspace(
  config: ApiClientConfig,
  workspaceId: string,
): Promise<{ active_workspace_id: string; role: string }> {
  return apiRequest<{ active_workspace_id: string; role: string }>(
    config,
    `/workspaces/${encodeURIComponent(workspaceId)}/switch`,
    { method: "POST" },
  );
}

export async function renameWorkspace(
  config: ApiClientConfig,
  workspaceId: string,
  name: string,
): Promise<WorkspaceSummary> {
  return apiRequest<WorkspaceSummary>(
    config,
    `/workspaces/${encodeURIComponent(workspaceId)}`,
    { method: "PATCH", body: { name } },
  );
}

export async function deleteWorkspace(
  config: ApiClientConfig,
  workspaceId: string,
  confirmName: string,
): Promise<{ deleted: boolean; workspace_id: string }> {
  return apiRequest<{ deleted: boolean; workspace_id: string }>(
    config,
    `/workspaces/${encodeURIComponent(workspaceId)}`,
    { method: "DELETE", body: { confirm_name: confirmName } },
  );
}

export async function fetchWorkspaceMembers(
  config: ApiClientConfig,
  workspaceId: string,
): Promise<WorkspaceMember[]> {
  const data = await apiRequest<{ count: number; members: WorkspaceMember[] }>(
    config,
    `/workspaces/${encodeURIComponent(workspaceId)}/members`,
  );
  return data.members;
}

export async function addWorkspaceMember(
  config: ApiClientConfig,
  workspaceId: string,
  payload: { email: string; role: WorkspaceRole },
): Promise<WorkspaceMember> {
  return apiRequest<WorkspaceMember>(
    config,
    `/workspaces/${encodeURIComponent(workspaceId)}/members`,
    { method: "POST", body: payload },
  );
}

export async function updateMemberRole(
  config: ApiClientConfig,
  workspaceId: string,
  userId: string,
  role: WorkspaceRole,
): Promise<WorkspaceMember> {
  return apiRequest<WorkspaceMember>(
    config,
    `/workspaces/${encodeURIComponent(workspaceId)}/members/${encodeURIComponent(userId)}`,
    { method: "PATCH", body: { role } },
  );
}

export async function removeWorkspaceMember(
  config: ApiClientConfig,
  workspaceId: string,
  userId: string,
): Promise<void> {
  await apiRequest<{ removed: boolean }>(
    config,
    `/workspaces/${encodeURIComponent(workspaceId)}/members/${encodeURIComponent(userId)}`,
    { method: "DELETE" },
  );
}
