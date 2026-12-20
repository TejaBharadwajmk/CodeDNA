import { apiRequest, type ApiClientConfig } from "./api";
import type {
  AuditLogEntry,
  AuditLogFilters,
  HealthResponse,
  ToolDefinition,
} from "../types/api";

export async function fetchHealth(baseUrl: string): Promise<HealthResponse> {
  return apiRequest<HealthResponse>(
    { baseUrl, adminKey: "" },
    "/health",
    { requireAdmin: false },
  );
}

export async function fetchTools(config: ApiClientConfig): Promise<ToolDefinition[]> {
  const data = await apiRequest<{ count: number; tools: ToolDefinition[] }>(
    config,
    "/tools",
  );
  return data.tools;
}

export async function fetchAuditLogs(
  config: ApiClientConfig,
  filters: AuditLogFilters = {},
): Promise<AuditLogEntry[]> {
  const data = await apiRequest<{ count: number; logs: AuditLogEntry[] }>(
    config,
    "/audit-logs",
    {
      params: {
        limit: filters.limit ?? 200,
        task_id: filters.task_id,
        decision: filters.decision,
        tool_name: filters.tool_name,
        search: filters.search,
        date_from: filters.date_from,
        date_to: filters.date_to,
      },
    },
  );
  return data.logs;
}
