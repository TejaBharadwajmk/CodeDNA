export const UPSTREAM_ORIGIN = "https://codedna-api.onrender.com";

interface PagesContext {
  request: Request;
}

/**
 * Map incoming `/api/*` request URL to the fixed Render upstream origin,
 * stripping only the leading `/api` prefix and preserving query parameters.
 */
export function buildUpstreamUrl(
  requestUrl: string,
  upstreamOrigin: string = UPSTREAM_ORIGIN,
): string {
  const incoming = new URL(requestUrl);
  const strippedPath = incoming.pathname.replace(/^\/api(?=\/|$)/, "") || "/";
  return `${upstreamOrigin}${strippedPath}${incoming.search}`;
}

/**
 * Rewrite an upstream `Set-Cookie` header so cookies remain host-only on
 * Cloudflare Pages, map `/auth` refresh cookie paths to `/api/auth`, and
 * preserve `/` and deletion/expiration attributes.
 */
export function rewriteSetCookieHeader(cookieHeader: string): string {
  const parts = cookieHeader.split(";").map((part) => part.trim()).filter(Boolean);
  if (parts.length === 0) return cookieHeader;

  const [nameValue, ...attrs] = parts;
  const rewrittenAttrs: string[] = [];

  for (const attr of attrs) {
    const eqIdx = attr.indexOf("=");
    const key = (eqIdx >= 0 ? attr.slice(0, eqIdx) : attr).trim().toLowerCase();
    const val = eqIdx >= 0 ? attr.slice(eqIdx + 1).trim() : "";

    // Strip Domain so the browser scopes cookies strictly as host-only to pages.dev
    if (key === "domain") {
      continue;
    }

    if (key === "path") {
      if (val === "/auth" || val === "/auth/") {
        rewrittenAttrs.push("Path=/api/auth");
      } else {
        rewrittenAttrs.push(`Path=${val || "/"}`);
      }
      continue;
    }

    rewrittenAttrs.push(attr);
  }

  return [nameValue, ...rewrittenAttrs].join("; ");
}

function getSetCookieHeaders(headers: Headers): string[] {
  const withGetSetCookie = headers as Headers & { getSetCookie?: () => string[] };
  if (typeof withGetSetCookie.getSetCookie === "function") {
    return withGetSetCookie.getSetCookie();
  }
  const single = headers.get("set-cookie");
  return single ? [single] : [];
}

export async function onRequest(context: PagesContext): Promise<Response> {
  const { request } = context;
  const targetUrl = buildUpstreamUrl(request.url);

  const forwardHeaders = new Headers(request.headers);
  forwardHeaders.delete("host");
  forwardHeaders.delete("cf-connecting-ip");
  forwardHeaders.delete("cf-ipcountry");
  forwardHeaders.delete("cf-ray");
  forwardHeaders.delete("cf-visitor");

  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  const upstreamResponse = await fetch(targetUrl, {
    method: request.method,
    headers: forwardHeaders,
    body: hasBody ? request.body : undefined,
    redirect: "manual",
  });

  const responseHeaders = new Headers(upstreamResponse.headers);
  responseHeaders.delete("set-cookie");

  for (const rawCookie of getSetCookieHeaders(upstreamResponse.headers)) {
    responseHeaders.append("set-cookie", rewriteSetCookieHeader(rawCookie));
  }

  return new Response(upstreamResponse.body, {
    status: upstreamResponse.status,
    statusText: upstreamResponse.statusText,
    headers: responseHeaders,
  });
}
