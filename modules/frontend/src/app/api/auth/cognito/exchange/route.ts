import { NextResponse, type NextRequest } from "next/server";

import { applyAuthResponseHeaders, jsonAuthError } from "@/lib/auth-http";
import { backendFetch } from "@/lib/backend";
import { setTenantChoiceCookie } from "@/lib/oauth-server";

type ExchangeBody = {
  id_token?: string;
  next?: string | null;
};

export async function POST(request: NextRequest) {
  let body: ExchangeBody;
  try {
    body = (await request.json()) as ExchangeBody;
  } catch {
    return jsonAuthError(422, "VALIDATION_ERROR", "Invalid Cognito exchange body");
  }
  const idToken = typeof body.id_token === "string" ? body.id_token.trim() : "";
  if (idToken.length < 20) {
    return jsonAuthError(422, "VALIDATION_ERROR", "id_token required");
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
    if (token.selection_required && token.selection_token && token.tenants && token.tenants.length > 0) {
      const response = applyAuthResponseHeaders(
        NextResponse.json({ ok: true, next: "/login/select-tenant" }),
      );
      setTenantChoiceCookie(response, {
        selectionToken: token.selection_token,
        tenants: token.tenants,
        nextPath: typeof body.next === "string" && body.next.startsWith("/") ? body.next : "/",
        exp: Math.floor(Date.now() / 1000) + 5 * 60,
      });
      return response;
    }
    return jsonAuthError(401, "AUTH_FAILED", "Cognito identity not eligible");
  } catch {
    return jsonAuthError(401, "AUTH_FAILED", "Cognito identity not eligible");
  }
}
