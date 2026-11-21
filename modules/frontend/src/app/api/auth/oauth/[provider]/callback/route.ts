import { NextResponse, type NextRequest } from "next/server";

import { backendFetch } from "@/lib/backend";
import { applyAuthResponseHeaders, publicRequestOrigin } from "@/lib/auth-http";
import { clearOAuthTransactionCookie, setTenantChoiceCookie, stateSecret } from "@/lib/oauth-server";
import {
  OAUTH_TXN_COOKIE,
  isOAuthProvider,
  openOAuthTransaction,
  statesMatch,
} from "@/lib/oauth-transaction";

function failureRedirect(request: NextRequest): NextResponse {
  const login = new URL("/login", publicRequestOrigin(request));
  login.searchParams.set("error", "sign_in_failed");
  const response = applyAuthResponseHeaders(NextResponse.redirect(login, 303));
  clearOAuthTransactionCookie(response);
  return response;
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ provider: string }> },
) {
  const { provider: providerParam } = await context.params;
  const secret = stateSecret();
  if (!isOAuthProvider(providerParam) || secret == null) {
    return failureRedirect(request);
  }

  const sealed = request.cookies.get(OAUTH_TXN_COOKIE)?.value;
  const transaction = openOAuthTransaction(sealed, secret);
  const code = request.nextUrl.searchParams.get("code") ?? "";
  const state = request.nextUrl.searchParams.get("state") ?? "";
  if (
    transaction == null ||
    transaction.provider !== providerParam ||
    !statesMatch(transaction.state, state) ||
    !code
  ) {
    return failureRedirect(request);
  }

  try {
    const token = await backendFetch<{
      access_token?: string | null;
      expires_in?: number | null;
      selection_required?: boolean;
      selection_token?: string | null;
      tenants?: { slug: string; name: string }[];
    }>("/api/v1/auth/oauth/callback", {
      method: "POST",
      token: null,
      body: {
        provider: providerParam,
        tenant_slug: transaction.tenantSlug,
        redirect_uri: transaction.redirectUri,
        code,
        code_verifier: transaction.codeVerifier,
        nonce: transaction.nonce,
        state: transaction.state,
      },
    });
    // Empty tenants is valid: verified identity with no memberships can request access.
    if (token.selection_required && token.selection_token && Array.isArray(token.tenants)) {
      const destination = new URL("/login/select-tenant", publicRequestOrigin(request));
      const response = applyAuthResponseHeaders(NextResponse.redirect(destination, 303));
      clearOAuthTransactionCookie(response);
      setTenantChoiceCookie(response, {
        selectionToken: token.selection_token,
        tenants: token.tenants,
        nextPath: transaction.nextPath,
        exp: Math.floor(Date.now() / 1000) + 5 * 60,
      });
      return response;
    }
    return failureRedirect(request);
  } catch {
    return failureRedirect(request);
  }
}
