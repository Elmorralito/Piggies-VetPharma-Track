import { NextResponse, type NextRequest } from "next/server";

import {
  applyAuthResponseHeaders,
  isTrustedSameOriginRequest,
  jsonAuthError,
} from "@/lib/auth-http";
import { backendFetch } from "@/lib/backend";
import { idTokenFromEdge } from "@/lib/cognito-edge";
import { setTenantChoiceCookie, stateSecret } from "@/lib/oauth-server";
import { safePostLoginPath } from "@/lib/safe-path";

type ExchangeBody = {
  id_token?: string;
  next?: string | null;
};

function allowIdTokenBody(): boolean {
  return process.env.ALLOW_COGNITO_ID_TOKEN_BODY === "true";
}

export async function POST(request: NextRequest) {
  if (!isTrustedSameOriginRequest(request)) {
    return jsonAuthError(403, "FORBIDDEN_ORIGIN", "Same-origin request required");
  }

  let body: ExchangeBody = {};
  try {
    body = (await request.json()) as ExchangeBody;
  } catch {
    // Empty body is fine when Envoy forwards the IdToken cookie/header.
  }

  const fromBody = typeof body.id_token === "string" ? body.id_token.trim() : "";
  const bodyToken = fromBody.length >= 20 && allowIdTokenBody() ? fromBody : "";
  const idToken = bodyToken || idTokenFromEdge(request);
  if (!idToken || idToken.length < 20) {
    return jsonAuthError(422, "VALIDATION_ERROR", "id_token required");
  }
  if (stateSecret() == null) {
    return jsonAuthError(503, "MISCONFIGURED", "OAUTH_STATE_SECRET is required for tenant choice");
  }

  try {
    const token = await backendFetch<{
      selection_required?: boolean;
      selection_token?: string | null;
      tenants?: { slug: string; name: string }[];
    }>("/api/v1/auth/cognito/exchange", {
      method: "POST",
      token: null,
      body: { id_token: idToken },
    });
    // Empty tenants is valid: verified identity with no memberships can request access.
    if (token.selection_required && token.selection_token && Array.isArray(token.tenants)) {
      const response = applyAuthResponseHeaders(
        NextResponse.json({ ok: true, next: "/login/select-tenant" }),
      );
      setTenantChoiceCookie(response, {
        selectionToken: token.selection_token,
        tenants: token.tenants,
        nextPath: safePostLoginPath(typeof body.next === "string" ? body.next : null),
        exp: Math.floor(Date.now() / 1000) + 5 * 60,
      });
      return response;
    }
    return jsonAuthError(401, "AUTH_FAILED", "Cognito identity not eligible");
  } catch {
    return jsonAuthError(401, "AUTH_FAILED", "Cognito identity not eligible");
  }
}
