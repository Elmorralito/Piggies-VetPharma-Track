import type { MessageCatalog } from "@/i18n/messages/en_US";

export type GlobalSearchKind =
  | "transaction"
  | "item"
  | "purchase_order"
  | "purchase_request"
  | "replenishment_request";

export type GlobalSearchHit = {
  kind: GlobalSearchKind;
  id: string;
  title: string;
  subtitle: string;
  occurred_at: string | null;
  status: string | null;
  site_id: string | null;
  item_id: string | null;
  bin_id: string | null;
  quantity: string | null;
  quantity_uom: string | null;
  actor_email: string | null;
  actor_display_name: string | null;
  flags: string[];
};

export type GlobalSearchResponse = {
  q: string;
  kinds: GlobalSearchKind[];
  /** Working-bin bias the API actually applied (null when outside the caller's sites). */
  bin_id: string | null;
  /** Explicit site filter echoed back. */
  site_id: string | null;
  /** Sites the caller may read from; null means tenant-wide. */
  site_ids: string[] | null;
  limit: number;
  items: GlobalSearchHit[];
};

/** Where a hit navigates when opened. */
export function hitHref(hit: GlobalSearchHit): string {
  switch (hit.kind) {
    case "item":
      return `/catalog/items/${encodeURIComponent(hit.id)}`;
    case "transaction":
      return `/ledger?txn=${encodeURIComponent(hit.id)}`;
    case "purchase_order":
      return `/procurement?po=${encodeURIComponent(hit.id)}`;
    case "purchase_request":
      return `/procurement?tab=requests&pr=${encodeURIComponent(hit.id)}`;
    case "replenishment_request":
      return `/replenishment?request=${encodeURIComponent(hit.id)}`;
    default:
      return "/";
  }
}

export function kindLabel(kind: GlobalSearchKind, search: MessageCatalog["search"]): string {
  switch (kind) {
    case "item":
      return search.kindItem;
    case "transaction":
      return search.kindTransaction;
    case "purchase_order":
      return search.kindPurchaseOrder;
    case "purchase_request":
      return search.kindPurchaseRequest;
    case "replenishment_request":
      return search.kindReplenishmentRequest;
    default:
      return kind;
  }
}

export const KIND_BADGE: Record<GlobalSearchKind, string> = {
  item: "bg-teal-soft text-teal-deep border-teal/30",
  transaction: "bg-surface-sunken text-ink border-line",
  purchase_order: "bg-warn-soft text-warn border-warn",
  purchase_request: "bg-ok-soft text-ok border-ok",
  replenishment_request: "bg-block-soft text-block border-block",
};
