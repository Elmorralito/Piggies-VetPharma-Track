import { NextResponse } from "next/server";

import { backendFetch } from "@/lib/backend";
import { ApiClientError } from "@/lib/errors";
import {
  LOGIN_FIELD_LIMITS,
  applyAuthResponseHeaders,
  isTrustedSameOriginRequest,
  jsonAuthError,
  setSessionCookie,
} from "@/lib/auth-http";

type LoginBody = {
  tenant_slug?: unknown;
  email?: unknown;
  password?: unknown;
};

function asBoundedString(value: unknown, max: number): string | null {
  if (typeof value !== "string") return null;
  if (value.length > max) return null;
  return value;
}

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

  let body: LoginBody;
  try {
    body = JSON.parse(raw) as LoginBody;
  } catch {
    return jsonAuthError(422, "VALIDATION_ERROR", "Invalid JSON body");
  }

  const tenantRaw = asBoundedString(body.tenant_slug, LOGIN_FIELD_LIMITS.tenant_slug);
  const emailRaw = asBoundedString(body.email, LOGIN_FIELD_LIMITS.email);
  const password = asBoundedString(body.password, LOGIN_FIELD_LIMITS.password);

  if (tenantRaw == null || emailRaw == null || password == null) {
    return jsonAuthError(422, "VALIDATION_ERROR", "Invalid login fields");
  }

  const tenant_slug = tenantRaw.trim();
  const email = emailRaw.trim();
  if (!tenant_slug || !email || !password) {
    return jsonAuthError(
      422,
      "VALIDATION_ERROR",
      "tenant_slug, email, and password are required",
    );
  }

  try {
    const token = await backendFetch<{
      access_token: string;
      token_type: string;
      expires_in: number;
    }>("/api/v1/auth/token", {
      method: "POST",
      body: { tenant_slug, email, password },
      token: null,
    });

    if (!token.access_token || typeof token.access_token !== "string") {
      return jsonAuthError(502, "LOGIN_FAILED", "Unable to sign in");
    }

    const response = applyAuthResponseHeaders(
      NextResponse.json({
        ok: true,
        expires_in: token.expires_in,
      }),
    );
    setSessionCookie(response, token.access_token, token.expires_in);
    return response;
  } catch (err) {
    if (err instanceof ApiClientError) {
      // Uniform client message for auth failures — avoid account enumeration / detail leak.
      if (err.status === 401 || err.status === 403) {
        return jsonAuthError(401, "INVALID_CREDENTIALS", "Invalid credentials");
      }
      return jsonAuthError(
        err.status >= 400 && err.status < 600 ? err.status : 502,
        err.errorCode || "LOGIN_FAILED",
        err.message || "Unable to sign in",
      );
    }
    return jsonAuthError(502, "LOGIN_FAILED", "Unable to sign in");
  }
}
