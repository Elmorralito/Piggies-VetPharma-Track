/**
 * Workbench module access rules and display-only gate.
 * Kept free of `@/` / cross-file runtime imports so `node --test` can load it directly.
 * ACL checks mirror `acl.ts` (keep in sync).
 */

import type { AuthContext, TenantSettings } from "./types";

const ROLE_TENANT_ADMIN = "tenant_admin";

function hasTenantAdmin(auth: AuthContext): boolean {
  return auth.site_role_grants.some((g) => g.role_code === ROLE_TENANT_ADMIN);
}

function grantRoleCodes(auth: AuthContext): Set<string> {
  return new Set(auth.site_role_grants.map((g) => g.role_code));
}

function hasPermission(auth: AuthContext, permission: string): boolean {
  if (hasTenantAdmin(auth)) return true;
  return (auth.site_permissions ?? []).some((row) => row.permissions.includes(permission));
}

export type ModuleFlag = keyof Pick<
  TenantSettings,
  | "compliance_module_enabled"
  | "replenishment_module_enabled"
  | "transfers_module_enabled"
  | "ledger_module_enabled"
  | "feed_mill_module_enabled"
  | "consume_module_enabled"
  | "procurement_requests_enabled"
  | "procurement_orders_enabled"
  | "procurement_receive_enabled"
>;

export type ModuleAccess = {
  /** Null = every signed-in user. */
  roles: readonly string[] | null;
  /** Granted when the caller holds any of these permissions, including via a custom role. */
  permissions?: readonly string[];
  /** When set, the module is hidden unless the matching tenant settings flag is true. */
  moduleFlag?: ModuleFlag;
  /** Hidden when every listed flag is off. Any one left on keeps the module visible. */
  moduleFlagsAny?: readonly ModuleFlag[];
};

export type AccessDecision = "allowed" | "disabled" | "forbidden";

/** Display-only decision — the API still fail-closes on 403. */
export function moduleAccessDecision(
  access: ModuleAccess,
  auth: AuthContext,
  settings: TenantSettings,
): AccessDecision {
  if (access.moduleFlag && !settings[access.moduleFlag]) return "disabled";
  if (access.moduleFlagsAny?.every((flag) => !settings[flag])) return "disabled";
  if (access.roles === null) return "allowed";
  if (hasTenantAdmin(auth)) return "allowed";
  // When permissions are declared, they are authoritative (custom roles + builtins).
  // Role codes alone must not open a module the API will 403.
  const perms = access.permissions ?? [];
  if (perms.length > 0) {
    return perms.some((permission) => hasPermission(auth, permission)) ? "allowed" : "forbidden";
  }
  const codes = grantRoleCodes(auth);
  if (access.roles.some((role) => codes.has(role))) return "allowed";
  return "forbidden";
}

const OPEN: ModuleAccess = { roles: null };

/** Shared access rules for nav, help guides, and optional help sections. */
export const MODULE_ACCESS = {
  open: OPEN,
  locations: {
    roles: ["inventory_manager"],
    permissions: ["locations.read", "locations.write", "locations.manage"],
  },
  suppliers: {
    roles: ["inventory_manager"],
    permissions: ["suppliers.read", "suppliers.write", "suppliers.manage"],
  },
  catalog: {
    roles: ["inventory_manager"],
    permissions: ["catalog.read", "catalog.write", "catalog.manage"],
  },
  consume: {
    roles: ["inventory_manager"],
    permissions: ["stock.read", "stock.write", "stock.consume"],
    moduleFlag: "consume_module_enabled",
  },
  procurement: {
    roles: [
      "inventory_manager",
      "approver",
      "procurement_requests",
      "procurement_orders",
      "procurement_receive",
    ],
    permissions: [
      "procurement.requests",
      "procurement.requests.read",
      "procurement.requests.write",
      "procurement.orders",
      "procurement.orders.read",
      "procurement.orders.write",
      "procurement.receive",
      "procurement.receive.read",
      "procurement.receive.write",
      "procurement.approve",
    ],
    moduleFlagsAny: [
      "procurement_requests_enabled",
      "procurement_orders_enabled",
      "procurement_receive_enabled",
    ],
  },
  procurementRequests: {
    roles: ["inventory_manager", "approver", "procurement_requests", "procurement_orders"],
    permissions: [
      "procurement.requests",
      "procurement.requests.read",
      "procurement.requests.write",
      "procurement.approve",
      "procurement.orders",
      "procurement.orders.read",
      "procurement.orders.write",
    ],
    moduleFlag: "procurement_requests_enabled",
  },
  procurementOrders: {
    roles: ["inventory_manager", "procurement_orders"],
    permissions: ["procurement.orders", "procurement.orders.read", "procurement.orders.write"],
    moduleFlag: "procurement_orders_enabled",
  },
  procurementReceive: {
    roles: ["inventory_manager", "procurement_receive"],
    permissions: ["procurement.receive", "procurement.receive.read", "procurement.receive.write"],
    moduleFlag: "procurement_receive_enabled",
  },
  receiptIntake: {
    roles: ["inventory_manager"],
    permissions: ["receipts.read", "receipts.write", "receipts.intake"],
  },
  transfers: {
    roles: ["inventory_manager"],
    permissions: ["transfers.read", "transfers.write", "transfers.manage"],
    moduleFlag: "transfers_module_enabled",
  },
  ledger: {
    roles: ["inventory_manager"],
    permissions: ["ledger.read", "ledger.write", "ledger.correct"],
    moduleFlag: "ledger_module_enabled",
  },
  replenishment: {
    roles: ["inventory_manager", "approver"],
    permissions: [
      "replenishment.read",
      "replenishment.write",
      "replenishment.manage",
      "replenishment.approve",
    ],
    moduleFlag: "replenishment_module_enabled",
  },
  replenishmentManage: {
    roles: ["inventory_manager"],
    permissions: ["replenishment.read", "replenishment.write", "replenishment.manage"],
    moduleFlag: "replenishment_module_enabled",
  },
  replenishmentApprove: {
    roles: ["approver"],
    permissions: ["replenishment.approve"],
    moduleFlag: "replenishment_module_enabled",
  },
  compliance: {
    roles: ["veterinarian"],
    permissions: ["compliance.read", "compliance.write", "compliance.manage"],
    moduleFlag: "compliance_module_enabled",
  },
  feedMill: {
    roles: ["inventory_manager"],
    permissions: ["feed_mill.read", "feed_mill.write", "feed_mill.manage"],
    moduleFlag: "feed_mill_module_enabled",
  },
  feedStorage: {
    roles: ["inventory_manager"],
    permissions: ["stock.read", "receipts.read", "locations.read"],
  },
  insights: {
    roles: ["director"],
    permissions: ["insights.view"],
  },
  insightsExpiry: {
    roles: ["director"],
    permissions: ["insights.view"],
    moduleFlag: "compliance_module_enabled",
  },
  adminConsole: { roles: ["tenant_admin"] },
  adminGrants: {
    roles: ["tenant_admin", "inventory_manager"],
    permissions: ["grants.read", "grants.write", "grants.assign"],
  },
} as const satisfies Record<string, ModuleAccess>;
