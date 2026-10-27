import { NextResponse } from "next/server";

import { backendFetch } from "@/lib/backend";
import { ApiClientError } from "@/lib/errors";
import {
  LOGIN_FIELD_LIMITS,
  applyAuthResponseHeaders,
  isTrustedSameOriginRequest,
  jsonAuthError,
} from "@/lib/auth-http";
import { setTenantChoiceCookie } from "@/lib/oauth-server";
import { safePostLoginPath } from "@/lib/safe-path";

type LoginBody = {
  email?: unknown;
  password?: unknown;
  next?: unknown;
  mfa_code?: unknown;
  mfa_session?: unknown;
  mfa_challenge?: unknown;
};

type SelectionBody = {
  selection_token?: string;
  tenants?: { slug: string; name: string }[];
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

  const emailRaw = asBoundedString(body.email, LOGIN_FIELD_LIMITS.email);
  const password = asBoundedString(body.password, LOGIN_FIELD_LIMITS.password);
  const nextRaw = asBoundedString(body.next, 512);

  if (emailRaw == null || password == null) {
    return jsonAuthError(422, "VALIDATION_ERROR", "Invalid login fields");
  }

  const email = emailRaw.trim();
  if (!email || !password) {
    return jsonAuthError(422, "VALIDATION_ERROR", "email and password are required");
  }

  const mfaCode = asBoundedString(body.mfa_code, 16);
  const mfaSession = asBoundedString(body.mfa_session, 2048);
  const mfaChallenge = asBoundedString(body.mfa_challenge, 64);

  try {
    const selection = await backendFetch<
      SelectionBody & {
        mfa_required?: boolean;
        mfa_session?: string;
        mfa_challenge?: string;
        username?: string;
      }
    >("/api/v1/auth/token", {
      method: "POST",
      body: {
        email,
        password,
        ...(mfaCode && mfaSession
          ? {
              mfa_code: mfaCode,
              mfa_session: mfaSession,
              mfa_challenge: mfaChallenge,
            }
          : {}),
      },
      token: null,
    });

    if (selection.mfa_required === true && selection.mfa_session && selection.mfa_challenge) {
      return applyAuthResponseHeaders(
        NextResponse.json({
          mfa_required: true,
          mfa_session: selection.mfa_session,
          mfa_challenge: selection.mfa_challenge,
          username: selection.username ?? email,
        }),
      );
    }

    if (!selection.selection_token || !selection.tenants || selection.tenants.length === 0) {
      return jsonAuthError(502, "LOGIN_FAILED", "Unable to sign in");
    }

    const response = applyAuthResponseHeaders(NextResponse.json({ ok: true, next: "/login/select-tenant" }));
    setTenantChoiceCookie(response, {
      selectionToken: selection.selection_token,
      tenants: selection.tenants,
      nextPath: safePostLoginPath(nextRaw),
      exp: Math.floor(Date.now() / 1000) + 5 * 60,
    });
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
