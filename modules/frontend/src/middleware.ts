import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { safePostLoginPath } from "@/lib/safe-path";

const SESSION_COOKIE = process.env.SESSION_COOKIE_NAME?.trim() || "vp_session";

const PUBLIC_PATHS = ["/login", "/api/auth/login", "/api/auth/logout", "/api/auth/oauth"];

function isApiPath(pathname: string): boolean {
  return pathname === "/api" || pathname.startsWith("/api/");
}

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const isPublic =
    PUBLIC_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`)) ||
    pathname.startsWith("/_next") ||
    pathname.startsWith("/favicon");

  const token = request.cookies.get(SESSION_COOKIE)?.value;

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

    const login = new URL("/login", request.url);
    if (login.hostname === "0.0.0.0" || login.hostname === "::") {
      login.hostname = "127.0.0.1";
    }
    const next = safePostLoginPath(`${pathname}${request.nextUrl.search}`);
    if (next !== "/") {
      login.searchParams.set("next", next);
    }
    return NextResponse.redirect(login);
  }

  if (pathname === "/login" && token) {
    const home = new URL("/", request.url);
    if (home.hostname === "0.0.0.0" || home.hostname === "::") {
      home.hostname = "127.0.0.1";
    }
    return NextResponse.redirect(home);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)"],
};
