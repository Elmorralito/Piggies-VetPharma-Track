/** Client-side ACL helpers. Display-only — API still fail-closes on 403. */

import type { AuthContext } from "@/lib/types";

export const ROLE_TENANT_ADMIN = "tenant_admin";

export function hasTenantAdmin(auth: AuthContext): boolean {
  return auth.site_role_grants.some((g) => g.role_code === ROLE_TENANT_ADMIN);
}

export function grantRoleCodes(auth: AuthContext): Set<string> {
  return new Set(auth.site_role_grants.map((g) => g.role_code));
}
