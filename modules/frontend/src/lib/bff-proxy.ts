import { createBffProxy, type BffProxyParams } from "@papita/next-bff";

import { SESSION_END_CODES } from "./session-end-codes.ts";

/**
 * Top-level `/api/v1/*` route prefixes derived from
 * `modules/backend/tests/contracts/openapi.v1.json`.
 */
export const PROXY_ALLOW_PREFIXES = [
  "/admin",
  "/auth",
  "/authorization",
  "/compliance",
  "/consumption-tracking",
  "/counts",
  "/custom-codes",
  "/feed-mill",
  "/feed-storage",
  "/insights",
  "/items",
  "/ledger",
  "/locations",
  "/procurement",
  "/production-stages",
  "/products",
  "/purchase-requests",
  "/replenishment",
  "/search",
  "/stock",
  "/tenant",
  "/transfers",
  "/uom",
] as const;

/** Cap mirrored with BFF auth limits — stops oversized proxy bodies before upstream. */
export const PROXY_MAX_BODY_BYTES = 1_048_576;

/**
 * Raised body cap for base64-encoded 10 MiB PDF/image upload routes
 * (`MAX_ATTACHMENT_BYTES` / `MAX_RECEIPT_PDF_BYTES` = 10 MiB → ~13.34 MiB base64 + JSON envelope).
 */
export const PROXY_ATTACHMENT_MAX_BODY_BYTES = 15 * 1024 * 1024;

export function isAttachmentUploadRequest(method: string, path: readonly string[]): boolean {
  const upper = method.toUpperCase();
  if (path.length !== 4 || !path[2]) return false;
  if (
    upper === "POST" &&
    path[0] === "procurement" &&
    path[1] === "purchase-orders" &&
    path[3] === "attachments"
  ) {
    return true;
  }
  if (
    upper === "PUT" &&
    path[0] === "procurement" &&
    path[1] === "receipt-imports" &&
    path[3] === "document"
  ) {
    return true;
  }
  return false;
}

const LOOPBACK_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

function toTrustedOrigin(raw: string | null | undefined): string | null {
  const trimmed = raw?.trim().replace(/\/+$/, "");
  if (!trimmed) return null;
  try {
    const url = new URL(trimmed);
    const ok =
      url.protocol === "https:" ||
      (url.protocol === "http:" && LOOPBACK_HOSTS.has(url.hostname));
    if (!ok || url.username || url.password) return null;
    return url.origin;
  } catch {
    return null;
  }
}

/**
 * Build the `trustedOrigins` list for `@papita/next-bff` CSRF checks.
 * Includes `PUBLIC_APP_ORIGIN` (needed behind Envoy/CloudFront/Docker) plus
 * matching loopback aliases in non-production environments.
 */
export function resolveProxyTrustedOrigins(
  publicAppOrigin: string | null | undefined = process.env.PUBLIC_APP_ORIGIN,
  nodeEnv: string | undefined = process.env.NODE_ENV,
): string[] {
  const origins = new Set<string>();
  const configured = toTrustedOrigin(publicAppOrigin);
  if (configured) {
    origins.add(configured);
    const url = new URL(configured);
    if (url.protocol === "http:" && LOOPBACK_HOSTS.has(url.hostname)) {
      const port = url.port ? `:${url.port}` : "";
      origins.add(`http://localhost${port}`);
      origins.add(`http://127.0.0.1${port}`);
    }
  }
  if (nodeEnv !== "production") {
    origins.add("http://localhost:3000");
    origins.add("http://127.0.0.1:3000");
  }
  return [...origins];
}

function buildClearCookieHeader(cookieName: string, secure: boolean): string {
  const parts = [
    `${cookieName}=`,
    "Path=/",
    "HttpOnly",
    "SameSite=Strict",
    "Max-Age=0",
    "Expires=Thu, 01 Jan 1970 00:00:00 GMT",
  ];
  if (secure) parts.push("Secure");
  return parts.join("; ");
}

export interface AppBffProxyConfig {
  upstreamOrigin: string;
  sessionCookie: string;
  sessionCookieSecure: boolean;
  trustedOrigins?: readonly string[];
  fetch?: typeof fetch;
}

/**
 * App-configured `@papita/next-bff` proxy handler.
 * Preserves `SESSION_END_CODES`-scoped 401 cookie clearing and `SESSION_COOKIE_SECURE`
 * semantics in Step 7a while delegating URL sanitization, CSRF, body limits,
 * idempotency enforcement, and binary streaming to `createBffProxy`.
 */
export function createAppBffProxyHandler(config: AppBffProxyConfig) {
  const shared = {
    upstreamOrigin: config.upstreamOrigin,
    upstreamPrefix: "/api/v1",
    mountPath: "/api/proxy",
    allowPrefixes: PROXY_ALLOW_PREFIXES,
    sessionCookie: config.sessionCookie,
    requireSession: true,
    requireIdempotencyKey: true,
    clearSessionOnUpstream401: false,
    trustedOrigins: config.trustedOrigins ?? resolveProxyTrustedOrigins(),
    ...(config.fetch ? { fetch: config.fetch } : {}),
  };
  const defaultProxy = createBffProxy({
    ...shared,
    maxBodyBytes: PROXY_MAX_BODY_BYTES,
  });
  const attachmentProxy = createBffProxy({
    ...shared,
    maxBodyBytes: PROXY_ATTACHMENT_MAX_BODY_BYTES,
  });

  return async function appBffProxy(
    request: Request,
    context: { params: Promise<BffProxyParams> | BffProxyParams },
  ): Promise<Response> {
    const resolvedParams = await context.params;
    const proxy = isAttachmentUploadRequest(request.method, resolvedParams.path)
      ? attachmentProxy
      : defaultProxy;
    const response = await proxy(request, resolvedParams);
    if (response.status !== 401) {
      return response;
    }

    let shouldClear = false;
    try {
      const parsed = (await response.clone().json()) as {
        error?: { error_code?: unknown };
      } | null;
      const code = parsed?.error?.error_code;
      if (typeof code === "string" && SESSION_END_CODES.has(code)) {
        shouldClear = true;
      }
    } catch {
      shouldClear = false;
    }

    if (!shouldClear) {
      return response;
    }

    const headers = new Headers(response.headers);
    headers.append(
      "Set-Cookie",
      buildClearCookieHeader(config.sessionCookie, config.sessionCookieSecure),
    );
    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers,
    });
  };
}
