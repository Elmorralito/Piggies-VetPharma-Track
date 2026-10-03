/** Client-side ACL helpers. Display-only — API still fail-closes on 403. */

import type { AuthContext } from "@/lib/types";

export const ROLE_TENANT_ADMIN = "tenant_admin";

export function hasTenantAdmin(auth: AuthContext): boolean {
  return auth.site_role_grants.some((g) => g.role_code === ROLE_TENANT_ADMIN);
}

export function grantRoleCodes(auth: AuthContext): Set<string> {
  return new Set(auth.site_role_grants.map((g) => g.role_code));
}

/** True when a grant at ``siteId`` (or any site, when omitted) bundles ``permission``. */
export function hasPermission(auth: AuthContext, permission: string, siteId?: string | null): boolean {
  if (hasTenantAdmin(auth)) return true;
  return (auth.site_permissions ?? []).some(
    (row) => (siteId ? row.site_id === siteId : true) && row.permissions.includes(permission),
  );
}
