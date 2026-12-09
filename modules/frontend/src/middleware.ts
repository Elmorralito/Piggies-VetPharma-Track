import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { browserLoopbackOrigin } from "@/lib/origin-match";
import { safePostLoginPath } from "@/lib/safe-path";

const SESSION_COOKIE = process.env.SESSION_COOKIE_NAME?.trim() || "vp_session";

const PUBLIC_PATHS = [
  "/login",
  "/logged-out",
  "/oidc/cognito-logout",
  "/api/auth/login",
  "/api/auth/logout",
  "/api/auth/oauth",
  "/api/auth/cognito",
  "/api/auth/access-request",
  "/swagger-ui",
  "/robots.txt",
];

function isApiPath(pathname: string): boolean {
  return pathname === "/api" || pathname.startsWith("/api/");
}

function isLoopbackHostname(hostname: string): boolean {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, "");
  return host === "localhost" || host === "127.0.0.1" || host === "::1";
}

/**
 * Prefer PUBLIC_APP_ORIGIN; never emit 0.0.0.0/:: listen-address redirects.
 * On loopback, keep the host the browser used (localhost vs 127.0.0.1).
 */
function redirectOrigin(request: NextRequest): string {
  const url = new URL(request.url);
  if (url.hostname === "0.0.0.0" || url.hostname === "[::]" || url.hostname === "::") {
    url.hostname = "127.0.0.1";
  }
  const listenOrigin = browserLoopbackOrigin(url.origin, request.headers.get("host")) ?? url.origin;

  const configured = process.env.PUBLIC_APP_ORIGIN?.trim().replace(/\/$/, "");
  if (configured) {
    try {
      const configuredOrigin = new URL(configured).origin;
      if (
        isLoopbackHostname(url.hostname) &&
        isLoopbackHostname(new URL(configuredOrigin).hostname)
      ) {
        return listenOrigin;
      }
      return configuredOrigin;
    } catch {
      // fall through
    }
  }
  return listenOrigin;
}

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const isPublic =
    PUBLIC_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`)) ||
    pathname.startsWith("/_next") ||
    pathname.startsWith("/favicon");

  const token = request.cookies.get(SESSION_COOKIE)?.value;
  const origin = redirectOrigin(request);

  if (!isPublic && !token) {
    // API clients must get JSON 401 — never an HTML login redirect (breaks fetch()).
    if (isApiPath(pathname)) {
      return NextResponse.json(
        {
          error: {
            error_code: "UNAUTHORIZED",
            message: "Sign in required",
          },
        },
        { status: 401 },
      );
    }

    const login = new URL("/login", origin);
    const next = safePostLoginPath(`${pathname}${request.nextUrl.search}`);
    if (next !== "/") {
      login.searchParams.set("next", next);
    }
    return NextResponse.redirect(login);
  }

  if (pathname === "/login" && token) {
    return NextResponse.redirect(new URL("/", origin));
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)"],
};
