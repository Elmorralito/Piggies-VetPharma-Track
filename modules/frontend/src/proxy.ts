import { createAuthProxy, type CspOptions } from "@papita/next-bff";
import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { browserLoopbackOrigin } from "@/lib/origin-match";
import { safePostLoginPath } from "@/lib/safe-path";

const SESSION_COOKIE = process.env.SESSION_COOKIE_NAME?.trim() || "vp_session";

const PUBLIC_PATHS = [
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
  const listenOrigin =
    browserLoopbackOrigin(url.origin, request.headers.get("host")) ?? url.origin;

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

function buildCspOptions(): CspOptions {
  const isDev = process.env.NODE_ENV === "development";
  return {
    extraStyleSrc: ["https://fonts.googleapis.com"],
    extraFontSrc: ["https://fonts.gstatic.com", "data:"],
    // Dev-only allowance so impeccable live mode can connect.
    extraConnectSrc: isDev ? ["http://localhost:8400"] : [],
    // Preserve React inline style={{ ... }} across charts and workbench controls.
    allowInlineStyleAttributes: true,
    developmentEval: true,
    upgradeInsecureRequests:
      process.env.NODE_ENV === "production" &&
      process.env.SESSION_COOKIE_SECURE === "true",
  };
}

/** Receipt intake previews stored PDFs from an in-memory blob: URL inside an iframe. */
function withBlobFrameSrc(csp: string | null): string | null {
  if (!csp) return null;
  if (/(?:^|;\s*)frame-src\s/i.test(csp)) return csp;
  return `${csp}; frame-src 'self' blob:`;
}

const authProxy = createAuthProxy({
  publicPaths: PUBLIC_PATHS,
  loginPath: "/login",
  sessionCookieName: SESSION_COOKIE,
  csp: buildCspOptions(),
});

export function proxy(request: NextRequest): Response {
  const { pathname } = request.nextUrl;
  const token = request.cookies.get(SESSION_COOKIE)?.value;

  if (pathname === "/login" && token) {
    return NextResponse.redirect(new URL("/", redirectOrigin(request)));
  }

  let preparedCsp: string | null = null;
  const result = authProxy(request, ({ requestHeaders, csp }) => {
    preparedCsp = withBlobFrameSrc(csp);
    if (preparedCsp) {
      requestHeaders.set("Content-Security-Policy", preparedCsp);
    }
    return NextResponse.next({
      request: { headers: requestHeaders },
    });
  });

  if (!result) {
    return NextResponse.next();
  }

  // Keep loopback host and safe post-login redirect parity on 307 redirects to /login.
  if (result.status === 307 && result.headers.get("location")?.startsWith("/login")) {
    const login = new URL("/login", redirectOrigin(request));
    const next = safePostLoginPath(`${pathname}${request.nextUrl.search}`);
    if (next !== "/") {
      login.searchParams.set("next", next);
    }
    const redirect = NextResponse.redirect(login, 307);
    const csp = withBlobFrameSrc(result.headers.get("content-security-policy"));
    if (csp) redirect.headers.set("Content-Security-Policy", csp);
    redirect.headers.set("Cache-Control", "no-store");
    return redirect;
  }

  const finalCsp = preparedCsp ?? withBlobFrameSrc(result.headers.get("content-security-policy"));
  if (finalCsp) {
    result.headers.set("Content-Security-Policy", finalCsp);
  }
  return result;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)"],
};
