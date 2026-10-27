import { NextResponse } from "next/server";

import { backendFetch } from "@/lib/backend";
import {
  LOGIN_FIELD_LIMITS,
  applyAuthResponseHeaders,
  isTrustedSameOriginRequest,
  jsonAuthError,
  publicRequestOrigin,
} from "@/lib/auth-http";
import {
  cognitoLangFromLocale,
  isCognitoAuthorizeUrl,
  newPkcePair,
  randomToken,
  setCognitoTxnCookie,
  type CognitoFederatedIdp,
} from "@/lib/cognito-oauth";
import { ApiClientError } from "@/lib/errors";
import { safePostLoginPath } from "@/lib/safe-path";

type StartBody = {
  identity_provider?: unknown;
  next?: unknown;
  lang?: unknown;
  login_hint?: unknown;
};

const IDPS = new Set<CognitoFederatedIdp>(["Google", "GitHub"]);

export async function POST(request: Request) {
  if (!isTrustedSameOriginRequest(request)) {
    return jsonAuthError(403, "FORBIDDEN_ORIGIN", "Same-origin request required");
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

  const idpRaw = typeof body.identity_provider === "string" ? body.identity_provider.trim() : "";
  const identityProvider = idpRaw === "" ? "" : IDPS.has(idpRaw as CognitoFederatedIdp) ? (idpRaw as CognitoFederatedIdp) : null;
  if (identityProvider === null) {
    return jsonAuthError(422, "VALIDATION_ERROR", "Invalid identity_provider");
  }

  const nextPath = safePostLoginPath(typeof body.next === "string" ? body.next : null);
  const lang =
    typeof body.lang === "string" ? cognitoLangFromLocale(body.lang) : null;
  const loginHint =
    typeof body.login_hint === "string" && body.login_hint.length <= LOGIN_FIELD_LIMITS.email
      ? body.login_hint.trim()
      : "";

  const redirectUri = `${publicRequestOrigin(request)}/api/auth/cognito/callback`;
  const { verifier, challenge } = newPkcePair();
  const state = randomToken();

  try {
    const started = await backendFetch<{ authorization_url?: string }>("/api/v1/auth/cognito/authorize", {
      method: "POST",
      token: null,
      body: {
        redirect_uri: redirectUri,
        state,
        code_challenge: challenge,
        identity_provider: identityProvider || null,
        lang,
        login_hint: loginHint || null,
      },
    });
    const authorizationUrl = started.authorization_url ?? "";
    if (!isCognitoAuthorizeUrl(authorizationUrl)) {
      return jsonAuthError(502, "LOGIN_FAILED", "Unable to sign in");
    }
    const response = applyAuthResponseHeaders(NextResponse.json({ authorization_url: authorizationUrl }));
    setCognitoTxnCookie(response, {
      state,
      codeVerifier: verifier,
      redirectUri,
      nextPath,
      identityProvider: identityProvider || "",
      exp: Math.floor(Date.now() / 1000) + 10 * 60,
    });
    return response;
  } catch (err) {
    if (err instanceof ApiClientError && (err.status === 401 || err.status === 403 || err.status === 404)) {
      return jsonAuthError(404, "OAUTH_PROVIDER_DISABLED", "Sign-in provider is not available");
    }
    return jsonAuthError(502, "LOGIN_FAILED", "Unable to sign in");
  }
}
