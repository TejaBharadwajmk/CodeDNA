import { describe, expect, it, vi, afterEach } from "vitest";
import {
  UPSTREAM_ORIGIN,
  buildUpstreamUrl,
  onRequest,
  rewriteSetCookieHeader,
} from "../../functions/api/[[path]]";
import { apiRequest } from "../services/api";

describe("Cloudflare Pages same-site /api proxy", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("strips /api prefix, preserves query params, and locks to Render upstream", () => {
    expect(
      buildUpstreamUrl("https://codedna-c48.pages.dev/api/auth/me"),
    ).toBe(`${UPSTREAM_ORIGIN}/auth/me`);

    expect(
      buildUpstreamUrl(
        "https://codedna-c48.pages.dev/api/audit-logs?limit=50&decision=BLOCK",
      ),
    ).toBe(`${UPSTREAM_ORIGIN}/audit-logs?limit=50&decision=BLOCK`);

    expect(buildUpstreamUrl("https://codedna-c48.pages.dev/api")).toBe(
      `${UPSTREAM_ORIGIN}/`,
    );
  });

  it("rewrites /auth cookie paths to /api/auth, preserves /, and strips Domain", () => {
    const refreshCookie =
      "codedna_refresh=tok123; Domain=codedna-api.onrender.com; HttpOnly; Max-Age=604800; Path=/auth; SameSite=Lax; Secure";
    expect(rewriteSetCookieHeader(refreshCookie)).toBe(
      "codedna_refresh=tok123; HttpOnly; Max-Age=604800; Path=/api/auth; SameSite=Lax; Secure",
    );

    const accessCookie =
      "codedna_access=jwt123; HttpOnly; Max-Age=900; Path=/; SameSite=Lax; Secure";
    expect(rewriteSetCookieHeader(accessCookie)).toBe(
      "codedna_access=jwt123; HttpOnly; Max-Age=900; Path=/; SameSite=Lax; Secure",
    );

    const deletedRefresh =
      "codedna_refresh=; Expires=Thu, 01 Jan 1970 00:00:00 GMT; HttpOnly; Max-Age=0; Path=/auth; SameSite=Lax; Secure";
    expect(rewriteSetCookieHeader(deletedRefresh)).toBe(
      "codedna_refresh=; Expires=Thu, 01 Jan 1970 00:00:00 GMT; HttpOnly; Max-Age=0; Path=/api/auth; SameSite=Lax; Secure",
    );
  });

  it("forwards auth/CSRF/workspace headers and preserves multiple rewritten Set-Cookie headers", async () => {
    const upstreamHeaders = new Headers({ "content-type": "application/json" });
    upstreamHeaders.append(
      "set-cookie",
      "codedna_access=abc; HttpOnly; Path=/; SameSite=Lax; Secure",
    );
    upstreamHeaders.append(
      "set-cookie",
      "codedna_refresh=def; HttpOnly; Path=/auth; SameSite=Lax; Secure",
    );
    upstreamHeaders.append(
      "set-cookie",
      "codedna_csrf=ghi; Path=/; SameSite=Lax; Secure",
    );

    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: upstreamHeaders,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const req = new Request("https://codedna-c48.pages.dev/api/tasks", {
      method: "POST",
      headers: {
        "content-type": "application/json",
        cookie: "codedna_access=old; codedna_csrf=ghi",
        authorization: "Bearer user-jwt",
        "x-csrf-token": "ghi",
        "x-workspace-id": "ws-123",
      },
      body: JSON.stringify({ name: "agent-1", scopes: ["notes:read"] }),
    });

    const resp = await onRequest({ request: req });
    expect(resp.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(1);

    const [calledUrl, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(calledUrl).toBe("https://codedna-api.onrender.com/tasks");
    expect(init.method).toBe("POST");
    expect(init.redirect).toBe("manual");

    const sentHeaders = init.headers as Headers;
    expect(sentHeaders.get("cookie")).toBe("codedna_access=old; codedna_csrf=ghi");
    expect(sentHeaders.get("authorization")).toBe("Bearer user-jwt");
    expect(sentHeaders.get("x-csrf-token")).toBe("ghi");
    expect(sentHeaders.get("x-workspace-id")).toBe("ws-123");

    const getSetCookie = (resp.headers as Headers & { getSetCookie?: () => string[] }).getSetCookie;
    const outCookies = typeof getSetCookie === "function" ? getSetCookie.call(resp.headers) : [];
    expect(outCookies).toEqual([
      "codedna_access=abc; HttpOnly; Path=/; SameSite=Lax; Secure",
      "codedna_refresh=def; HttpOnly; Path=/api/auth; SameSite=Lax; Secure",
      "codedna_csrf=ghi; Path=/; SameSite=Lax; Secure",
    ]);
  });

  it("apiRequest resolves relative /api baseUrl against window.location.origin with credentials", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "healthy" }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await apiRequest<{ status: string }>(
      { baseUrl: "/api", workspaceId: "ws-1", csrfToken: "csrf-xyz" },
      "/tasks",
      { method: "POST", body: { name: "test" } },
    );

    expect(result.status).toBe("healthy");
    const [calledUrl, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(calledUrl).toBe(`${window.location.origin}/api/tasks`);
    expect(init.credentials).toBe("include");
    expect((init.headers as Record<string, string>)["x-csrf-token"]).toBe("csrf-xyz");
    expect((init.headers as Record<string, string>)["x-workspace-id"]).toBe("ws-1");
  });
});
