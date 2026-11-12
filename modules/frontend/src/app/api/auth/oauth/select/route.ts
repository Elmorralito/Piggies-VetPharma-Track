import { NextResponse, type NextRequest } from "next/server";

import { backendFetch } from "@/lib/backend";
import {
  applyAuthResponseHeaders,
  isTrustedSameOriginRequest,
  jsonAuthError,
  setSessionCookie,
} from "@/lib/auth-http";
import { ApiClientError } from "@/lib/errors";
import { resolveLandingRoute } from "@/lib/insightsTriage";
import { clearTenantChoiceCookie, stateSecret } from "@/lib/oauth-server";
import { TENANT_CHOICE_COOKIE, openTenantChoice } from "@/lib/oauth-transaction";
import { safePostLoginPath } from "@/lib/safe-path";
import type { AuthContext } from "@/lib/types";

type DisplayConfig = { landing_route_by_role?: Record<string, string> };

export async function POST(request: NextRequest) {
  if (!isTrustedSameOriginRequest(request)) {
    return jsonAuthError(403, "FORBIDDEN_ORIGIN", "Same-origin request required");
  }

  const secret = stateSecret();
  const choice = secret == null ? null : openTenantChoice(request.cookies.get(TENANT_CHOICE_COOKIE)?.value, secret);
  if (choice == null) {
    return jsonAuthError(401, "INVALID_TOKEN", "Sign-in choice expired");
  }
  let body: { tenant_slug?: unknown };
  try {
    body = (await request.json()) as { tenant_slug?: unknown };
  } catch {
    return jsonAuthError(422, "VALIDATION_ERROR", "Invalid JSON body");
  }
  if (typeof body.tenant_slug !== "string" || !choice.tenants.some((tenant) => tenant.slug === body.tenant_slug)) {
    return jsonAuthError(401, "INVALID_CREDENTIALS", "Invalid credentials");
  }
  try {
    const token = await backendFetch<{ access_token: string; expires_in: number }>(
      "/api/v1/auth/oauth/select-tenant",
      {
        method: "POST",
        token: null,
        body: { selection_token: choice.selectionToken, tenant_slug: body.tenant_slug },
      },
    );
    // Prefer role landing; if /me fails, still honor a safe explicit return path.
    let next = safePostLoginPath(choice.nextPath);
    try {
      const me = await backendFetch<AuthContext>("/api/v1/auth/me", { token: token.access_token });
      let landingMap: Record<string, string> | undefined;
      try {
        const display = await backendFetch<DisplayConfig>("/api/v1/insights/display-config", {
          token: token.access_token,
        });
        landingMap = display.landing_route_by_role;
      } catch {
        // fall back to built-in director → /insights map
      }
      next = resolveLandingRoute(me, {
        explicitNext: choice.nextPath,
        map: landingMap && Object.keys(landingMap).length > 0 ? landingMap : undefined,
      });
    } catch {
      // keep safePostLoginPath(choice.nextPath) above
    }
    const response = applyAuthResponseHeaders(NextResponse.json({ next }));
    setSessionCookie(response, token.access_token, token.expires_in);
    clearTenantChoiceCookie(response);
    return response;
  } catch (err) {
    if (err instanceof ApiClientError) {
      return jsonAuthError(401, "INVALID_CREDENTIALS", "Invalid credentials");
    }
    return jsonAuthError(502, "LOGIN_FAILED", "Unable to sign in");
  }
}
