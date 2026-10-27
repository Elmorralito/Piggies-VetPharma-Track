import { NextResponse, type NextRequest } from "next/server";

import { backendFetch } from "@/lib/backend";
import {
  applyAuthResponseHeaders,
  isTrustedSameOriginRequest,
  jsonAuthError,
  LOGIN_FIELD_LIMITS,
} from "@/lib/auth-http";
import { stateSecret } from "@/lib/oauth-server";
import { TENANT_CHOICE_COOKIE, openTenantChoice } from "@/lib/oauth-transaction";

export async function POST(request: NextRequest) {
  if (!isTrustedSameOriginRequest(request)) {
    return jsonAuthError(403, "FORBIDDEN_ORIGIN", "Same-origin request required");
  }

  const secret = stateSecret();
  const choice = secret == null ? null : openTenantChoice(request.cookies.get(TENANT_CHOICE_COOKIE)?.value, secret);
  if (choice == null) {
    return jsonAuthError(401, "INVALID_TOKEN", "Sign-in choice expired");
  }

  let body: { tenant_slug?: unknown; message?: unknown };
  try {
    body = (await request.json()) as { tenant_slug?: unknown; message?: unknown };
  } catch {
    return jsonAuthError(400, "BAD_REQUEST", "Invalid JSON");
  }
  if (typeof body.tenant_slug !== "string" || body.tenant_slug.trim().length === 0) {
    return jsonAuthError(400, "BAD_REQUEST", "tenant_slug is required");
  }
  if (body.tenant_slug.trim().length > LOGIN_FIELD_LIMITS.tenant_slug) {
    return jsonAuthError(400, "BAD_REQUEST", "tenant_slug too long");
  }
  const message =
    typeof body.message === "string" && body.message.trim()
      ? body.message.trim().slice(0, 500)
      : undefined;

  try {
    await backendFetch<{ accepted: boolean }>("/api/v1/auth/tenant-access-requests", {
      method: "POST",
      token: null,
      body: {
        selection_token: choice.selectionToken,
        tenant_slug: body.tenant_slug.trim(),
        ...(message ? { message } : {}),
      },
    });
  } catch {
    // Still return generic acceptance to avoid oracles on upstream errors.
  }
  return applyAuthResponseHeaders(NextResponse.json({ accepted: true }, { status: 202 }));
}
