/** Workbench module registry: routes, access rules, and manual (help) anchors. */

import type { MessageCatalog } from "@/i18n/messages/en_US";
import { grantRoleCodes, hasPermission, hasTenantAdmin, ROLE_TENANT_ADMIN } from "@/lib/acl";
import type { AuthContext, TenantSettings } from "@/lib/types";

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
  const codes = grantRoleCodes(auth);
  if (access.roles.some((role) => codes.has(role))) return "allowed";
  if ((access.permissions ?? []).some((permission) => hasPermission(auth, permission))) {
    return "allowed";
  }
  return "forbidden";
}

/** Section anchors per manual page. Module titles may only link to these. */
export const HELP_ANCHORS = {
  "getting-started": [
    "overview",
    "sign-in",
    "account",
    "layout",
    "working-location",
    "search",
    "language",
    "roles",
    "permissions",
    "conventions",
    "faq",
  ],
  dashboard: [
    "overview",
    "before",
    "kpis",
    "triage",
    "situation",
    "working-stock",
    "balance-window",
    "balance",
    "filters",
    "chart",
    "statuses",
    "faq",
  ],
  insights: [
    "overview",
    "before",
    "access",
    "filters",
    "overview-page",
    "purchasing",
    "stock",
    "waste",
    "expiry",
    "balance",
    "statuses",
    "actions",
    "saved-views",
    "settings",
    "errors",
    "faq",
  ],
  locations: ["overview", "before", "hierarchy", "sites", "barns", "pens-bins", "tree", "rules", "errors", "faq"],
  suppliers: ["overview", "before", "register", "list", "rules", "errors", "faq"],
  catalog: [
    "overview",
    "before",
    "products",
    "medical",
    "items",
    "lists",
    "item-detail",
    "rules",
    "errors",
    "faq",
  ],
  consume: ["overview", "before", "modes", "screen", "steps", "vfd", "rules", "errors", "faq"],
  procurement: [
    "overview",
    "before",
    "tabs",
    "requests",
    "convert",
    "orders",
    "attachments",
    "receive",
    "statuses",
    "rules",
    "errors",
    "faq",
  ],
  "receipt-intake": ["overview", "before", "steps", "result", "states", "rules", "errors", "faq"],
  transfers: ["overview", "before", "screen", "steps", "statuses", "rules", "errors", "faq"],
  ledger: ["overview", "before", "search", "steps", "rules", "errors", "faq"],
  replenishment: ["overview", "before", "policy", "evaluate", "requests", "statuses", "rules", "errors", "faq"],
  compliance: [
    "overview",
    "before",
    "animal-groups",
    "issue-vfd",
    "vfd-list",
    "evidence",
    "withdrawal",
    "expiry-exposure",
    "rules",
    "errors",
    "faq",
  ],
  "feed-storage": ["overview", "before", "storage", "receipts", "consume", "control", "rules", "faq"],
  "feed-mill": ["overview", "before", "rations", "batches", "lists", "rules", "errors", "faq"],
  admin: [
    "overview",
    "before",
    "console",
    "user-management",
    "settings",
    "insights",
    "expiry",
    "insights-scope",
    "balance-window",
    "thresholds",
    "kpi-catalog",
    "landing",
    "audit",
    "users",
    "access-requests",
    "grants",
    "api-tokens",
    "custom-roles",
    "uom",
    "errors",
    "faq",
  ],
} as const;

export type HelpSlug = keyof typeof HELP_ANCHORS;
export type HelpAnchor<S extends HelpSlug> = (typeof HELP_ANCHORS)[S][number];

export type HelpEntry = {
  slug: HelpSlug;
  /** Workbench route the guide documents; null for platform-wide pages. */
  href: string | null;
  access: ModuleAccess;
};

const OPEN: ModuleAccess = { roles: null };

/** Shared access rules for nav, help guides, and optional help sections. */
export const MODULE_ACCESS = {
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
    roles: ["approver", "inventory_manager"],
    permissions: ["replenishment.approve"],
    moduleFlag: "replenishment_module_enabled",
  },
  compliance: {
    roles: ["veterinarian", "inventory_manager"],
    permissions: ["compliance.read", "compliance.write", "compliance.manage"],
    moduleFlag: "compliance_module_enabled",
  },
  feedMill: {
    roles: ["inventory_manager"],
    permissions: ["feed_mill.read", "feed_mill.write", "feed_mill.manage"],
    moduleFlag: "feed_mill_module_enabled",
  },
  feedStorage: {
    roles: ["inventory_manager", "director", "approver"],
    permissions: ["stock.read", "stock.consume", "receipts.read", "receipts.intake", "locations.read"],
  },
  insights: {
    roles: ["director", "inventory_manager", "approver", ROLE_TENANT_ADMIN],
    permissions: ["insights.view"],
  },
  insightsExpiry: {
    roles: ["director", "inventory_manager", "approver", ROLE_TENANT_ADMIN],
    permissions: ["insights.view"],
    moduleFlag: "compliance_module_enabled",
  },
  adminConsole: { roles: [ROLE_TENANT_ADMIN] },
  adminGrants: {
    roles: [ROLE_TENANT_ADMIN, "inventory_manager"],
    permissions: ["grants.read", "grants.write", "grants.assign"],
  },
} as const satisfies Record<string, ModuleAccess>;

/** Whether an Insights deep link should be a link. Forbidden modules stay text. */
export function insightLinkAllowed(href: string, auth: AuthContext, settings: TenantSettings): boolean {
  const access = href.startsWith("/procurement")
    ? MODULE_ACCESS.procurement
    : href.startsWith("/ledger")
      ? MODULE_ACCESS.ledger
      : href.startsWith("/transfers")
        ? MODULE_ACCESS.transfers
        : href.startsWith("/stock/consume")
          ? MODULE_ACCESS.consume
          : href.startsWith("/catalog")
            ? MODULE_ACCESS.catalog
            : href.startsWith("/replenishment")
              ? MODULE_ACCESS.replenishment
              : null;
  if (!access) return true;
  return moduleAccessDecision(access, auth, settings) === "allowed";
}

const ACCESS = MODULE_ACCESS;

export type NavGroup = "daily" | "catalog" | "setup" | "org";

export type NavModule = {
  href: string;
  labelKey: keyof MessageCatalog["nav"];
  helpSlug: HelpSlug;
  access: ModuleAccess;
  /** Sidebar section for scanability (barn staff vs admin). */
  group: NavGroup;
};

/** Sidebar order. Every entry must name the manual page that documents it. */
export const NAV_MODULES: readonly NavModule[] = [
  { href: "/", labelKey: "siteHome", helpSlug: "dashboard", access: OPEN, group: "daily" },
  {
    href: "/feed-storage",
    labelKey: "feedStorage",
    helpSlug: "feed-storage",
    access: ACCESS.feedStorage,
    group: "daily",
  },
  {
    href: "/stock/consume",
    labelKey: "consume",
    helpSlug: "consume",
    access: ACCESS.consume,
    group: "daily",
  },
  {
    href: "/transfers",
    labelKey: "transfers",
    helpSlug: "transfers",
    access: ACCESS.transfers,
    group: "daily",
  },
  {
    href: "/procurement/receipt-intake",
    labelKey: "receiptIntake",
    helpSlug: "receipt-intake",
    access: ACCESS.receiptIntake,
    group: "daily",
  },
  {
    href: "/replenishment",
    labelKey: "replenishment",
    helpSlug: "replenishment",
    access: ACCESS.replenishment,
    group: "daily",
  },
  {
    href: "/catalog",
    labelKey: "catalog",
    helpSlug: "catalog",
    access: ACCESS.catalog,
    group: "catalog",
  },
  {
    href: "/suppliers",
    labelKey: "suppliers",
    helpSlug: "suppliers",
    access: ACCESS.suppliers,
    group: "catalog",
  },
  {
    href: "/procurement",
    labelKey: "procurement",
    helpSlug: "procurement",
    access: ACCESS.procurement,
    group: "catalog",
  },
  {
    href: "/locations",
    labelKey: "locations",
    helpSlug: "locations",
    access: ACCESS.locations,
    group: "setup",
  },
  {
    href: "/ledger",
    labelKey: "ledger",
    helpSlug: "ledger",
    access: ACCESS.ledger,
    group: "setup",
  },
  {
    href: "/compliance",
    labelKey: "compliance",
    helpSlug: "compliance",
    access: ACCESS.compliance,
    group: "setup",
  },
  {
    href: "/feed-mill",
    labelKey: "feedMill",
    helpSlug: "feed-mill",
    access: ACCESS.feedMill,
    group: "setup",
  },
  {
    href: "/admin",
    labelKey: "adminConsole",
    helpSlug: "admin",
    access: ACCESS.adminConsole,
    group: "org",
  },
  {
    href: "/account",
    labelKey: "account",
    helpSlug: "getting-started",
    access: OPEN,
    group: "org",
  },
  {
    href: "/help",
    labelKey: "help",
    helpSlug: "getting-started",
    access: OPEN,
    group: "org",
  },
];

export const NAV_GROUP_LABEL: Record<NavGroup, keyof MessageCatalog["nav"]> = {
  daily: "groupDaily",
  catalog: "groupCatalog",
  setup: "groupSetup",
  org: "groupOrg",
};

/** Manual reading order. Admin help is also open to inventory managers, who can assign role grants. */
export const HELP_ENTRIES: readonly HelpEntry[] = [
  { slug: "getting-started", href: null, access: OPEN },
  ...NAV_MODULES.filter((item) => item.helpSlug !== "getting-started").flatMap((item): HelpEntry[] => {
    const entry: HelpEntry = {
      slug: item.helpSlug,
      href: item.href,
      access: item.helpSlug === "admin" ? MODULE_ACCESS.adminGrants : item.access,
    };
    // Insights lives inside the Dashboard tabs, so its manual page follows the Dashboard one.
    return item.helpSlug === "dashboard"
      ? [entry, { slug: "insights", href: "/insights/purchasing", access: MODULE_ACCESS.insights }]
      : [entry];
  }),
];

export function helpEntry(slug: string): HelpEntry | undefined {
  return HELP_ENTRIES.find((entry) => entry.slug === slug);
}

export function helpHref<S extends HelpSlug>(slug: S, anchor?: HelpAnchor<S>): string {
  return anchor ? `/help/${slug}#${anchor}` : `/help/${slug}`;
}
