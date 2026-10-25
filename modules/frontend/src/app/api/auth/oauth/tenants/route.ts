import { NextResponse, type NextRequest } from "next/server";

import { applyAuthResponseHeaders, jsonAuthError } from "@/lib/auth-http";
import { stateSecret } from "@/lib/oauth-server";
import { TENANT_CHOICE_COOKIE, openTenantChoice } from "@/lib/oauth-transaction";

export async function GET(request: NextRequest) {
  const secret = stateSecret();
  const choice = secret == null ? null : openTenantChoice(request.cookies.get(TENANT_CHOICE_COOKIE)?.value, secret);
  if (choice == null) {
    return jsonAuthError(401, "INVALID_TOKEN", "Sign-in choice expired");
  }
  return applyAuthResponseHeaders(
    NextResponse.json({
      tenants: choice.tenants.map((tenant) => ({ slug: tenant.slug, name: tenant.name })),
    }),
  );
}
