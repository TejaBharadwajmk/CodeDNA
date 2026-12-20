import { apiRequest, type ApiClientConfig } from "./api";
import type {
  PolicyCreateInput,
  PolicyRecord,
  PolicyUpdateInput,
} from "../types/api";

export async function fetchPolicies(config: ApiClientConfig): Promise<PolicyRecord[]> {
  const data = await apiRequest<{ count: number; policies: PolicyRecord[] }>(
    config,
    "/policies",
  );
  return data.policies;
}

export async function createPolicy(
  config: ApiClientConfig,
  payload: PolicyCreateInput,
): Promise<PolicyRecord> {
  return apiRequest<PolicyRecord>(config, "/policies", {
    method: "POST",
    body: payload,
  });
}

export async function updatePolicy(
  config: ApiClientConfig,
  policyId: string,
  payload: PolicyUpdateInput,
): Promise<PolicyRecord> {
  return apiRequest<PolicyRecord>(
    config,
    `/policies/${encodeURIComponent(policyId)}`,
    {
      method: "PATCH",
      body: payload,
    },
  );
}

export async function deletePolicy(
  config: ApiClientConfig,
  policyId: string,
): Promise<{ deleted: boolean; policy_id: string }> {
  return apiRequest<{ deleted: boolean; policy_id: string }>(
    config,
    `/policies/${encodeURIComponent(policyId)}`,
    { method: "DELETE" },
  );
}
