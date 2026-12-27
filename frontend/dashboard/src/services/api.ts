export class ApiError extends Error {
  status: number;
  detail: string;
  isNetworkError: boolean;

  constructor(message: string, status: number, detail?: string, isNetworkError = false) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail || message;
    this.isNetworkError = isNetworkError;
  }
}

export interface ApiClientConfig {
  baseUrl: string;
  workspaceId?: string | null;
  csrfToken?: string;
  adminKey?: string;
  timeoutMs?: number;
}

const DEFAULT_TIMEOUT_MS = 10000;

export function normalizeBaseUrl(url: string): string {
  const trimmed = url.trim().replace(/\/+$/, "");
  return trimmed || "/api";
}

function readCookie(name: string): string {
  if (typeof document === "undefined") return "";
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=")[1] || "") : "";
}

function mapStatusMessage(status: number, detail: string): string {
  switch (status) {
    case 400:
      return detail || "Bad request";
    case 401:
      return detail || "Authentication required";
    case 403:
      return detail || "Operation forbidden by security policy or role";
    case 404:
      return detail || "Requested resource was not found";
    case 409:
      return detail || "Conflict with current resource state";
    case 422:
      return detail || "Request validation failed";
    case 429:
      return detail || "Rate limit exceeded";
    case 503:
      return detail || "Service unavailable";
    default:
      return detail || `Server error (${status})`;
  }
}

export async function apiRequest<T>(
  config: ApiClientConfig,
  path: string,
  options: {
    method?: "GET" | "POST" | "PATCH" | "DELETE";
    body?: unknown;
    requireAdmin?: boolean;
    params?: Record<string, string | number | boolean | undefined>;
  } = {},
): Promise<T> {
  const { method = "GET", body, params } = options;
  const base = normalizeBaseUrl(config.baseUrl);
  const origin =
    typeof window !== "undefined" && window.location?.origin
      ? window.location.origin
      : "http://127.0.0.1:5173";
  const url = new URL(`${base}${path.startsWith("/") ? path : `/${path}`}`, origin);

  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }

  const headers: Record<string, string> = {};
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  if (config.workspaceId) {
    headers["x-workspace-id"] = config.workspaceId;
  }

  if (method !== "GET") {
    const csrf = config.csrfToken || readCookie("codedna_csrf");
    if (csrf) {
      headers["x-csrf-token"] = csrf;
    }
  }

  if (config.adminKey && config.adminKey.trim()) {
    headers["x-admin-key"] = config.adminKey.trim();
  }

  const controller = new AbortController();
  const timer = window.setTimeout(
    () => controller.abort(),
    config.timeoutMs ?? DEFAULT_TIMEOUT_MS,
  );

  try {
    const response = await fetch(url.toString(), {
      method,
      headers,
      credentials: "include",
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    if (!response.ok) {
      let detail = "";
      try {
        const errPayload = (await response.json()) as { detail?: unknown };
        if (errPayload && errPayload.detail !== undefined) {
          detail =
            typeof errPayload.detail === "string"
              ? errPayload.detail
              : JSON.stringify(errPayload.detail);
        }
      } catch {
        detail = response.statusText;
      }
      const message = mapStatusMessage(response.status, detail);
      throw new ApiError(message, response.status, detail);
    }

    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("Gateway request timed out", 0, "Request timed out", true);
    }
    throw new ApiError(
      "Unable to reach CodeDNA gateway",
      0,
      err instanceof Error ? err.message : "Network error",
      true,
    );
  } finally {
    window.clearTimeout(timer);
  }
}
