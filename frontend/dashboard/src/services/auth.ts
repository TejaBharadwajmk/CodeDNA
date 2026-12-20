import { apiRequest, type ApiClientConfig } from "./api";
import type { AuthSessionResponse } from "../types/api";

export async function registerUser(
  baseUrl: string,
  payload: {
    email: string;
    full_name: string;
    password: string;
    workspace_name?: string;
  },
): Promise<AuthSessionResponse> {
  return apiRequest<AuthSessionResponse>({ baseUrl }, "/auth/register", {
    method: "POST",
    body: payload,
  });
}

export async function loginUser(
  baseUrl: string,
  payload: { email: string; password: string },
): Promise<AuthSessionResponse> {
  return apiRequest<AuthSessionResponse>({ baseUrl }, "/auth/login", {
    method: "POST",
    body: payload,
  });
}

export async function logoutUser(config: ApiClientConfig): Promise<void> {
  await apiRequest<{ status: string }>(config, "/auth/logout", { method: "POST" });
}

export async function fetchCurrentUser(
  baseUrl: string,
): Promise<AuthSessionResponse> {
  return apiRequest<AuthSessionResponse>({ baseUrl }, "/auth/me");
}

export async function refreshAuthSession(
  config: ApiClientConfig,
): Promise<AuthSessionResponse> {
  return apiRequest<AuthSessionResponse>(config, "/auth/refresh", { method: "POST" });
}

export async function requestPasswordReset(
  baseUrl: string,
  email: string,
): Promise<{ message: string }> {
  return apiRequest<{ message: string }>({ baseUrl }, "/auth/forgot-password", {
    method: "POST",
    body: { email },
  });
}
