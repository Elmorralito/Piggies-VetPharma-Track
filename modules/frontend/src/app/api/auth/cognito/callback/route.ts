import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

import { backendFetch } from "@/lib/backend";
import {
  applyAuthResponseHeaders,
  publicRequestOrigin,
} from "@/lib/auth-http";
import {
  clearCognitoTxnCookie,
  openCognitoTxn,
  COGNITO_TXN_COOKIE,
} from "@/lib/cognito-oauth";
import { setTenantChoiceCookie } from "@/lib/oauth-server";
import { ApiClientError } from "@/lib/errors";

type SelectionBody = {
  selection_token?: string;
  tenants?: { slug: string; name: string }[];
};

function failRedirect(origin: string, code: string): NextResponse {
  const url = new URL("/login", origin);
  url.searchParams.set("error", code);
  const response = applyAuthResponseHeaders(NextResponse.redirect(url, 303));
  clearCognitoTxnCookie(response);
  return response;
}

/**
 * Cognito redirects here with ?code=&state=. Exchange via backend, then tenant select.
 */
export async function GET(request: NextRequest) {
  const origin = publicRequestOrigin(request);
  const url = new URL(request.url);
  const code = url.searchParams.get("code") ?? "";
  const state = url.searchParams.get("state") ?? "";
  const oauthError = url.searchParams.get("error");

  if (oauthError) {
    return failRedirect(origin, "sign_in_failed");
  }

  const txn = openCognitoTxn(request.cookies.get(COGNITO_TXN_COOKIE)?.value);
  if (txn == null || !code || !state || state !== txn.state) {
    return failRedirect(origin, "sign_in_failed");
  }

  try {
    const selection = await backendFetch<SelectionBody>("/api/v1/auth/cognito/callback", {
      method: "POST",
      token: null,
      body: {
        redirect_uri: txn.redirectUri,
        code,
        code_verifier: txn.codeVerifier,
      },
    });
    // Empty tenants is valid: verified identity with no memberships can request access.
    if (!selection.selection_token || !Array.isArray(selection.tenants)) {
      return failRedirect(origin, "sign_in_failed");
    }
    const dest = new URL("/login/select-tenant", origin);
    const response = applyAuthResponseHeaders(NextResponse.redirect(dest, 303));
    clearCognitoTxnCookie(response);
    setTenantChoiceCookie(response, {
      selectionToken: selection.selection_token,
      tenants: selection.tenants,
      nextPath: txn.nextPath,
      exp: Math.floor(Date.now() / 1000) + 5 * 60,
    });
    return response;
  } catch (err) {
    if (err instanceof ApiClientError && err.status === 401) {
      return failRedirect(origin, "sign_in_failed");
    }
    return failRedirect(origin, "sign_in_failed");
  }
}
