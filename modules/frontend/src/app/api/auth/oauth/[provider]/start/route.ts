import { NextResponse } from "next/server";

import { backendFetch } from "@/lib/backend";
import {
  LOGIN_FIELD_LIMITS,
  applyAuthResponseHeaders,
  isTrustedSameOriginRequest,
  jsonAuthError,
  publicRequestOrigin,
} from "@/lib/auth-http";
import { ApiClientError } from "@/lib/errors";
import {
  newPkcePair,
  randomToken,
  setOAuthTransactionCookie,
  stateSecret,
} from "@/lib/oauth-server";
import {
  OAUTH_TXN_MAX_AGE_SECONDS,
  isAllowedAuthorizationUrl,
  isOAuthProvider,
} from "@/lib/oauth-transaction";
import { safePostLoginPath } from "@/lib/safe-path";

type StartBody = {
  tenant_slug?: unknown;
  next?: unknown;
};

export async function POST(
  request: Request,
  context: { params: Promise<{ provider: string }> },
) {
  if (!isTrustedSameOriginRequest(request)) {
    return jsonAuthError(403, "FORBIDDEN_ORIGIN", "Same-origin request required");
  }
  const { provider: providerParam } = await context.params;
  if (!isOAuthProvider(providerParam) || stateSecret() == null) {
    return jsonAuthError(404, "OAUTH_PROVIDER_DISABLED", "Sign-in provider is not available");
  }

  const contentType = request.headers.get("content-type") ?? "";
  if (!contentType.toLowerCase().includes("application/json")) {
    return jsonAuthError(415, "UNSUPPORTED_MEDIA_TYPE", "Content-Type must be application/json");
  }
  const raw = await request.text();
  if (raw.length > LOGIN_FIELD_LIMITS.bodyBytes) {
    return jsonAuthError(413, "PAYLOAD_TOO_LARGE", "Request body too large");
  }
  let body: StartBody;
  try {
    body = JSON.parse(raw) as StartBody;
  } catch {
    return jsonAuthError(422, "VALIDATION_ERROR", "Invalid JSON body");
  }
  if (typeof body.tenant_slug !== "string" || body.tenant_slug.length > LOGIN_FIELD_LIMITS.tenant_slug) {
    return jsonAuthError(422, "VALIDATION_ERROR", "Invalid login fields");
  }
  const tenantSlug = body.tenant_slug.trim();
  const nextPath = safePostLoginPath(typeof body.next === "string" ? body.next : null);
  const redirectUri = `${publicRequestOrigin(request)}/api/auth/oauth/${providerParam}/callback`;
  const { verifier, challenge } = newPkcePair();
  const state = randomToken();
  const nonce = randomToken();

  try {
    const started = await backendFetch<{ authorization_url?: string }>("/api/v1/auth/oauth/authorize", {
      method: "POST",
      token: null,
      body: {
        provider: providerParam,
        tenant_slug: tenantSlug,
        redirect_uri: redirectUri,
        state,
        nonce,
        code_challenge: challenge,
      },
    });
    const authorizationUrl = started.authorization_url ?? "";
    if (!isAllowedAuthorizationUrl(providerParam, authorizationUrl)) {
      return jsonAuthError(502, "LOGIN_FAILED", "Unable to sign in");
    }
    const response = applyAuthResponseHeaders(NextResponse.json({ authorization_url: authorizationUrl }));
    setOAuthTransactionCookie(response, {
      provider: providerParam,
      state,
      codeVerifier: verifier,
      nonce,
      tenantSlug,
      redirectUri,
      nextPath,
      exp: Math.floor(Date.now() / 1000) + OAUTH_TXN_MAX_AGE_SECONDS,
    });
    return response;
  } catch (err) {
    if (err instanceof ApiClientError && (err.status === 401 || err.status === 403 || err.status === 404)) {
      return jsonAuthError(404, "OAUTH_PROVIDER_DISABLED", "Sign-in provider is not available");
    }
    return jsonAuthError(502, "LOGIN_FAILED", "Unable to sign in");
  }
}
