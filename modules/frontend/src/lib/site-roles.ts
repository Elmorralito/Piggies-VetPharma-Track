import type { MessageCatalog } from "@/i18n/messages/en_US";

/** Site-scoped roles assignable when approving an access request (not tenant_admin). */
export const ACCESS_REQUEST_ROLE_CODES = [
  "inventory_manager",
  "approver",
  "veterinarian",
  "procurement_requests",
  "procurement_orders",
  "procurement_receive",
  "director",
] as const;

export type AccessRequestRoleCode = (typeof ACCESS_REQUEST_ROLE_CODES)[number];

export function siteRoleLabel(t: MessageCatalog["admin"], code: string): string {
  switch (code) {
    case "tenant_admin":
      return t.roleTenantAdmin;
    case "inventory_manager":
      return t.roleInventoryManager;
    case "approver":
      return t.roleApprover;
    case "veterinarian":
      return t.roleVeterinarian;
    case "procurement_requests":
      return t.rolePurchaseRequests;
    case "procurement_orders":
      return t.rolePurchaseOrders;
    case "procurement_receive":
      return t.roleReceiveAtSite;
    case "director":
      return t.roleDirector;
    default:
      return code;
  }
}
