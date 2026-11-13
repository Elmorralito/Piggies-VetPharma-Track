/**
 * Typed user-manual content. Text supports `backtick` spans for on-screen labels and codes.
 * Every locale must provide every module, every glossary term, and only anchors from HELP_ANCHORS.
 */

import type { HelpAnchor, HelpSlug, ModuleAccess } from "@/lib/modules";

export type GlossaryId =
  | "tenant"
  | "tenant-slug"
  | "access-request"
  | "site"
  | "barn"
  | "pen"
  | "bin"
  | "default-storage"
  | "working-location"
  | "pen-bin-hierarchy"
  | "role"
  | "role-grant"
  | "permission"
  | "custom-role"
  | "tenant-admin"
  | "inventory-manager"
  | "approver"
  | "veterinarian"
  | "procurement-roles"
  | "reference-product"
  | "inventory-item"
  | "item-class"
  | "supplier"
  | "supplier-sku"
  | "uom"
  | "uom-type"
  | "base-uom"
  | "presentation"
  | "characteristics"
  | "how-to-apply"
  | "warnings"
  | "stage-applicability"
  | "active-ingredient"
  | "medical-product"
  | "storage-condition"
  | "controlled-schedule"
  | "soft-deactivate"
  | "ledger"
  | "ledger-transaction"
  | "movement-type"
  | "stock-on-hand"
  | "bin-contents"
  | "lot"
  | "lot-code"
  | "expiry-date"
  | "fefo"
  | "consumption"
  | "purchase-request"
  | "purchase-order"
  | "po-line"
  | "po-receipt"
  | "over-receipt"
  | "receipt-attachment"
  | "supplier-invoice-ref"
  | "receipt-import"
  | "transfer"
  | "transfer-legs"
  | "correction"
  | "stock-policy"
  | "reorder-point"
  | "average-daily-demand"
  | "lead-time"
  | "safety-stock"
  | "replenishment-request"
  | "dispatch"
  | "optimistic-version"
  | "vfd"
  | "vfd-version"
  | "vfd-revocation"
  | "animal-group"
  | "dose-limit"
  | "withdrawal-period"
  | "withdrawal-clearance"
  | "vfd-evidence"
  | "ration"
  | "ration-line"
  | "feed-batch"
  | "mill-lot-code"
  | "balance-report"
  | "moving-average-band"
  | "balance-window"
  | "insights"
  | "director"
  | "data-scope"
  | "scope-rule"
  | "committed-spend"
  | "received-spend"
  | "lot-cost"
  | "consumed-cost"
  | "days-of-cover"
  | "excess-stock"
  | "waste-rate"
  | "ppv"
  | "supplier-lead-time"
  | "fill-rate"
  | "expiry-bucket"
  | "provenance"
  | "override"
  | "saved-view"
  | "inventory-count"
  | "idempotency-key"
  | "module-flag"
  | "global-search"
  | "txn-id"
  | "uuid";

export type HelpFieldRow = { name: string; required: boolean; text: string };
export type HelpStatusRow = { status: string; text: string };
export type HelpErrorRow = { code: string; meaning: string; fix: string };

export type HelpBlock =
  | { kind: "p"; text: string }
  | { kind: "steps"; items: readonly string[] }
  | { kind: "list"; items: readonly string[] }
  | { kind: "fields"; rows: readonly HelpFieldRow[] }
  | { kind: "statuses"; rows: readonly HelpStatusRow[] }
  | { kind: "errors"; rows: readonly HelpErrorRow[] }
  | { kind: "note"; tone: "note" | "warn" | "tip"; text: string }
  | { kind: "subheading"; text: string };

export type HelpSection<A extends string> = {
  id: A;
  title: string;
  blocks: readonly HelpBlock[];
  /**
   * Optional tighter gate than the parent guide. When set, the section is hidden
   * unless the signed-in user passes the same roles / permissions / module-flag
   * check used for the sidebar.
   */
  access?: ModuleAccess;
};

export type HelpModuleContent<S extends HelpSlug> = {
  title: string;
  /** One-paragraph summary shown on the index card and under the page title. */
  summary: string;
  /** Who typically uses the module, shown as a lead line. */
  audience: string;
  sections: readonly HelpSection<HelpAnchor<S>>[];
  related: readonly HelpSlug[];
  terms: readonly GlossaryId[];
};

export type GlossaryEntry = {
  term: string;
  definition: string;
  example?: string;
  modules: readonly HelpSlug[];
};

export type HelpContent = {
  modules: { [S in HelpSlug]: HelpModuleContent<S> };
  glossary: Record<GlossaryId, GlossaryEntry>;
};
