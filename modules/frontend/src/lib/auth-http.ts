import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { clearTenantChoiceCookie } from "@/lib/oauth-server";
import { isLoopbackOrigin, originsMatch } from "@/lib/origin-match";
import { SESSION_COOKIE, sessionCookieSecure } from "@/lib/session";

export { originsMatch } from "@/lib/origin-match";

/** Max field sizes for login JSON (DoS / parser abuse). */
export const LOGIN_FIELD_LIMITS = {
  tenant_slug: 128,
  email: 320,
  password: 1024,
  bodyBytes: 8_192,
} as const;

/** Dead sessions. Callers must clear the browser cookie so /login can render. */
export const SESSION_END_CODES = new Set([
  "TOKEN_EXPIRED",
  "SESSION_IDLE_TIMEOUT",
  "MEMBERSHIP_INACTIVE",
  "INVALID_TOKEN",
]);

const MIN_SESSION_SECONDS = 60;
const MAX_SESSION_SECONDS = 60 * 60 * 24 * 7; // 7d

export function applyAuthResponseHeaders(response: NextResponse): NextResponse {
  response.headers.set("Cache-Control", "no-store, no-cache, must-revalidate, private");
  response.headers.set("Pragma", "no-cache");
  response.headers.set("Referrer-Policy", "no-referrer");
  return response;
}

function requestListenOrigin(request: Request): string {
  const url = new URL(request.url);
  if (url.hostname === "0.0.0.0" || url.hostname === "[::]" || url.hostname === "::") {
    url.hostname = "127.0.0.1";
  }
  return url.origin;
}

/**
 * True when the request is a same-origin browser call (or typed/bookmark navigation).
 * Blocks cross-site CSRF for state-changing auth endpoints.
 */
export function isTrustedSameOriginRequest(request: Request): boolean {
  const site = request.headers.get("sec-fetch-site")?.toLowerCase();
  if (site === "cross-site") return false;
  if (site === "same-origin" || site === "none") return true;

  // Compare to the public app origin — behind Envoy/CloudFront, request.url is the
  // internal pod URL and would falsely reject browser Origin/Referer checks.
  const expectedOrigin = publicRequestOrigin(request);
  const origin = request.headers.get("origin");
  if (origin) {
    try {
      return originsMatch(new URL(origin).origin, expectedOrigin);
    } catch {
      return false;
    }
  }

  const referer = request.headers.get("referer");
  if (referer) {
    try {
      return originsMatch(new URL(referer).origin, expectedOrigin);
    } catch {
      return false;
    }
  }

  // No Origin / Referer / Sec-Fetch-Site → untrusted (blocks bare curl CSRF probes).
  return false;
}

export function clampSessionMaxAge(expiresIn: unknown): number {
  const raw = typeof expiresIn === "number" ? expiresIn : Number(expiresIn);
  if (!Number.isFinite(raw)) return MIN_SESSION_SECONDS;
  return Math.min(MAX_SESSION_SECONDS, Math.max(MIN_SESSION_SECONDS, Math.trunc(raw)));
}

export function setSessionCookie(
  response: NextResponse,
  token: string,
  expiresIn: unknown,
): void {
  response.cookies.set({
    name: SESSION_COOKIE,
    value: token,
    httpOnly: true,
    secure: sessionCookieSecure(),
    sameSite: "strict",
    path: "/",
    maxAge: clampSessionMaxAge(expiresIn),
  });
}

export function clearSessionCookie(response: NextResponse): void {
  response.cookies.set({
    name: SESSION_COOKIE,
    value: "",
    httpOnly: true,
    secure: sessionCookieSecure(),
    sameSite: "strict",
    path: "/",
    maxAge: 0,
    expires: new Date(0),
  });
}

/**
 * Origin used in auth redirects. Prefer explicit PUBLIC_APP_ORIGIN.
 * Never reflect untrusted Host headers (open-redirect / cache poisoning).
 * On loopback, keep the host the browser actually used (localhost vs 127.0.0.1).
 */
export function publicRequestOrigin(request: Request): string {
  const listenOrigin = requestListenOrigin(request);

  let configuredOrigin: string | null = null;
  const configured = process.env.PUBLIC_APP_ORIGIN?.trim().replace(/\/$/, "");
  if (configured) {
    try {
      configuredOrigin = new URL(configured).origin;
    } catch {
      configuredOrigin = null;
    }
  }

  const headerOrigin = request.headers.get("origin");
  if (headerOrigin) {
    try {
      const browserOrigin = new URL(headerOrigin).origin;
      if (configuredOrigin && originsMatch(browserOrigin, configuredOrigin)) {
        return browserOrigin;
      }
      if (originsMatch(browserOrigin, listenOrigin)) {
        return browserOrigin;
      }
    } catch {
      // ignore malformed Origin
    }
  }

  if (
    configuredOrigin &&
    isLoopbackOrigin(listenOrigin) &&
    originsMatch(listenOrigin, configuredOrigin)
  ) {
    return listenOrigin;
  }

  if (configuredOrigin) return configuredOrigin;
  return listenOrigin;
}

/**
 * End Cognito Hosted UI / Managed Login session after clearing vp_session.
 * Bridge at /oidc/cognito-logout (OIDC-free) → Cognito /logout → /logged-out.
 */
export function cognitoLogoutBridgeEnabled(): boolean {
  const flag = process.env.PUBLIC_EDGE_OIDC_LOGOUT?.trim().toLowerCase();
  if (flag === "1" || flag === "true" || flag === "yes") return true;
  if (flag === "0" || flag === "false" || flag === "no") return false;
  return Boolean(process.env.COGNITO_HOSTED_UI_BASE_URL?.trim());
}

export function redirectToLogin(
  request: NextRequest,
  options: { clearSession: boolean },
): NextResponse {
  const origin = publicRequestOrigin(request);
  const path =
    options.clearSession && cognitoLogoutBridgeEnabled() ? "/oidc/cognito-logout" : "/login";
  const response = NextResponse.redirect(new URL(path, origin), 303);
  if (options.clearSession) {
    clearSessionCookie(response);
    clearTenantChoiceCookie(response);
  }
  return applyAuthResponseHeaders(response);
}

export function jsonAuthError(
  status: number,
  error_code: string,
  message: string,
): NextResponse {
  return applyAuthResponseHeaders(
    NextResponse.json({ error: { error_code, message } }, { status }),
  );
}
