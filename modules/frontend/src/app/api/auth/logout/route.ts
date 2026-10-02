import type { NextRequest } from "next/server";

import {
  isTrustedSameOriginRequest,
  jsonAuthError,
  redirectToLogin,
} from "@/lib/auth-http";

/**
 * Form POST from the workbench sign-out control.
 * Requires same-origin signals so cross-site POSTs cannot clear the session cookie.
 */
export async function POST(request: NextRequest) {
  if (!isTrustedSameOriginRequest(request)) {
    return jsonAuthError(403, "FORBIDDEN_ORIGIN", "Same-origin request required");
  }
  return redirectToLogin(request, { clearSession: true });
}

/**
 * Address-bar / same-tab navigation may clear the session.
 * Cross-site GET (classic logout CSRF via img/link) only redirects — cookie stays.
 */
export async function GET(request: NextRequest) {
  const clearSession = isTrustedSameOriginRequest(request);
  return redirectToLogin(request, { clearSession });
}
