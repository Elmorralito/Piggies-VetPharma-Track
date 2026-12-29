import type { NextRequest } from "next/server";

import {
  isTrustedSameOriginRequest,
  jsonAuthError,
  redirectToLogin,
} from "@/lib/auth-http";
import { apiOrigin, readSessionToken } from "@/lib/session";

async function revokeBackendSession(): Promise<void> {
  try {
    const token = await readSessionToken();
    if (!token) {
      return;
    }
    await fetch(`${apiOrigin()}/v1/auth/logout`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      signal: AbortSignal.timeout(3000),
      cache: "no-store",
    });
  } catch {
    // Best-effort: always clear the browser cookie even if backend is transiently unreachable.
  }
}

/**
 * Form POST from the workbench sign-out control.
 * Requires same-origin signals so cross-site POSTs cannot clear the session cookie.
 */
export async function POST(request: NextRequest) {
  if (!isTrustedSameOriginRequest(request)) {
    return jsonAuthError(403, "FORBIDDEN_ORIGIN", "Same-origin request required");
  }
  await revokeBackendSession();
  return redirectToLogin(request, { clearSession: true });
}

/**
 * Address-bar / same-tab navigation may clear the session.
 * Cross-site GET (classic logout CSRF via img/link) only redirects — cookie stays.
 */
export async function GET(request: NextRequest) {
  const clearSession = isTrustedSameOriginRequest(request);
  if (clearSession) {
    await revokeBackendSession();
  }
  return redirectToLogin(request, { clearSession });
}
