import { NextResponse } from "next/server";

import { backendFetch } from "@/lib/backend";
import { ApiClientError } from "@/lib/errors";
import { applyAuthResponseHeaders, jsonAuthError } from "@/lib/auth-http";
import { readSessionToken } from "@/lib/session";
import type { AuthContext } from "@/lib/types";

export async function GET() {
  const token = await readSessionToken();
  if (!token) {
    return jsonAuthError(401, "UNAUTHORIZED", "Sign in required");
  }

  try {
    const me = await backendFetch<AuthContext>("/api/v1/auth/me", { token });
    return applyAuthResponseHeaders(NextResponse.json(me));
  } catch (err) {
    if (err instanceof ApiClientError) {
      return jsonAuthError(
        err.status >= 400 && err.status < 600 ? err.status : 502,
        err.errorCode || "SESSION_INVALID",
        err.message || "Unable to resolve session",
      );
    }
    return jsonAuthError(502, "SESSION_INVALID", "Unable to resolve session");
  }
}
