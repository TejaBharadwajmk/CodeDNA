import { apiRequest, type ApiClientConfig } from "./api";
import type {
  AgentTask,
  AgentTaskCreated,
  RevokeTaskResponse,
  RotateTaskResponse,
  ScopeName,
} from "../types/api";

export async function fetchAgents(config: ApiClientConfig): Promise<AgentTask[]> {
  const data = await apiRequest<{ count: number; tasks: AgentTask[] }>(config, "/tasks");
  return data.tasks;
}

export async function fetchAgentById(
  config: ApiClientConfig,
  taskId: string,
): Promise<AgentTask> {
  return apiRequest<AgentTask>(config, `/tasks/${encodeURIComponent(taskId)}`);
}

export async function createAgent(
  config: ApiClientConfig,
  payload: { name: string; scopes: ScopeName[] },
): Promise<AgentTaskCreated> {
  return apiRequest<AgentTaskCreated>(config, "/tasks", {
    method: "POST",
    body: payload,
  });
}

export async function revokeAgent(
  config: ApiClientConfig,
  taskId: string,
): Promise<RevokeTaskResponse> {
  return apiRequest<RevokeTaskResponse>(
    config,
    `/tasks/${encodeURIComponent(taskId)}/revoke`,
    { method: "POST" },
  );
}

export async function rotateAgentToken(
  config: ApiClientConfig,
  taskId: string,
): Promise<RotateTaskResponse> {
  return apiRequest<RotateTaskResponse>(
    config,
    `/tasks/${encodeURIComponent(taskId)}/rotate`,
    { method: "POST" },
  );
}
