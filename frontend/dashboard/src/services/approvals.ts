import { apiRequest, type ApiClientConfig } from "./api";
import type { ApprovalRecord, ApprovalStatus } from "../types/api";

export async function fetchApprovals(
  config: ApiClientConfig,
  params?: { status?: ApprovalStatus; task_id?: string; limit?: number },
): Promise<ApprovalRecord[]> {
  const data = await apiRequest<{ count: number; approvals: ApprovalRecord[] }>(
    config,
    "/approvals",
    {
      params: {
        status: params?.status,
        task_id: params?.task_id,
        limit: params?.limit ?? 200,
      },
    },
  );
  return data.approvals;
}

export async function approveRequest(
  config: ApiClientConfig,
  approvalId: string,
  decisionNote?: string,
): Promise<ApprovalRecord> {
  return apiRequest<ApprovalRecord>(
    config,
    `/approvals/${encodeURIComponent(approvalId)}/approve`,
    {
      method: "POST",
      body: decisionNote ? { decision_note: decisionNote } : {},
    },
  );
}

export async function rejectRequest(
  config: ApiClientConfig,
  approvalId: string,
  decisionNote?: string,
): Promise<ApprovalRecord> {
  return apiRequest<ApprovalRecord>(
    config,
    `/approvals/${encodeURIComponent(approvalId)}/reject`,
    {
      method: "POST",
      body: decisionNote ? { decision_note: decisionNote } : {},
    },
  );
}
