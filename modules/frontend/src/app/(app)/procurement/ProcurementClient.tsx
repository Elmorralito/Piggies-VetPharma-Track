"use client";


import { Select } from "@/components/Select";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { LedgerCorrectionIcon, OrderDetailIcon, ReceiveArrivalIcon } from "@/components/icons/NavIcons";
import { AuditStamp } from "@/components/AuditStamp";
import { CurrencySelect } from "@/components/CurrencySelect";
import { DetailDialog } from "@/components/DetailDialog";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleDisabledNotice } from "@/components/ModuleDisabledNotice";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import {
  PrefsTable,
  PrefsTablePanel,
  productTagsFilterColumn,
  uniqueSortedTags,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { ApiClientError } from "@/lib/errors";
import { hasPermission } from "@/lib/acl";
import { apiFetch, formatApiError } from "@/lib/api";

import { mapPoolSettled } from "@/lib/asyncPool";
import { formatDate } from "@/lib/formatDate";
import { itemOptionLabel } from "@/lib/itemLabel";
import { locationLabel } from "@/lib/locationLabel";
import {
  getInventoryItems,
  getReferenceProducts,
  getSuppliers,
} from "@/lib/referenceData";
import type { InventoryItem, SiteNode } from "@/lib/types";

import { StatusToneChip } from "@/components/StatusToneChip";
import {
  normalizeProcurementStatusHighlightMode,
  statusChipTone,
  statusTableRowClass,
} from "@/lib/procurementStatusVisual";
import {
  mergePoStatusTones,
  PO_HEADER_STATUSES,
  type PoHeaderStatus,
  type PoStatusToneMap,
} from "@/lib/poStatusTones";

import { PoReceipts } from "./PoReceipts";
import {
  applyItemDefaultsToPoLine,
  createEmptyPoLine,
  serializePoLineDrafts,
  type PoLineDraft,
} from "./poLines";
import { oversizedReceipt, RECEIPT_ACCEPT, uploadReceipts } from "./receipts";

const RECEIPT_INPUT_CLASS =
  "w-full border border-line px-2.5 py-1.5 text-sm file:mr-3 file:border-0 file:bg-teal-soft file:px-2.5 file:py-1 file:text-teal-deep";

type ReceiptReview = {
  receipt_import_id: string | null;
  lines: { description: string; quantity: string; unit_cost: string | null; reason: string }[];
  totals: { label: string; amount_text: string }[];
};

function trimQty(value: string): string {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? String(parsed) : value;
}

function formatMoney(amount: number, currency: string): string {
  if (!Number.isFinite(amount)) return "—";
  return `${amount.toLocaleString(undefined, { maximumFractionDigits: 2 })} ${currency}`;
}

function lineValue(line: PurchaseOrderDetail["lines"][number]): number | null {
  if (!line.unit_cost) return null;
  const value = Number(line.qty_ordered) * Number(line.unit_cost);
  return Number.isFinite(value) ? value : null;
}

function sumLineValues(lines: PurchaseOrderDetail["lines"]): [string, number][] {
  const totals = new Map<string, number>();
  for (const line of lines) {
    if (line.cancelled_at) continue;
    const value = lineValue(line);
    if (value === null) continue;
    totals.set(line.currency, (totals.get(line.currency) ?? 0) + value);
  }
  return [...totals.entries()];
}

function OrderFact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-ink-muted">{label}</dt>
      <dd className="mt-0.5 text-sm text-ink break-words">{children}</dd>
    </div>
  );
}

function PoStatusBadge({
  status,
  label,
  poStatusTones,
  highlightMode,
}: {
  status: string;
  label: string;
  poStatusTones: PoStatusToneMap;
  highlightMode: ReturnType<typeof normalizeProcurementStatusHighlightMode>;
}) {
  const semantic = poStatusTones[status as PoHeaderStatus] ?? "neutral";
  return (
    <StatusToneChip
      label={label}
      tone={statusChipTone(semantic, highlightMode)}
      struck={status === "CANCELLED"}
    />
  );
}

function OrderDetail({
  po,
  supplierName,
  siteName,
  sites,
  itemById,
  onPurchaseDate,
  onDestinationSite,
  onApprove,
  approving,
  actionError,
  onCancelOrder,
  onCancelLine,
  onError,
  onProvisionCatalog,
  receiptBacked,
  ledgerEnabled,
  poStatusTones,
  statusHighlightMode,
}: {
  po: PurchaseOrderDetail;
  supplierName: string | null;
  siteName: string | null;
  sites: SiteNode[];
  itemById: Record<string, InventoryItem>;
  onPurchaseDate: (value: string) => void;
  onDestinationSite: (siteId: string) => Promise<void> | void;
  onApprove: () => void;
  approving: boolean;
  actionError: { title: string; guidance: string } | null;
  onCancelOrder: () => void;
  onCancelLine: (lineId: string) => void;
  onError: (error: { title: string; guidance: string }) => void;
  onProvisionCatalog?: () => void;
  receiptBacked: boolean;
  ledgerEnabled: boolean;
  poStatusTones: PoStatusToneMap;
  statusHighlightMode: ReturnType<typeof normalizeProcurementStatusHighlightMode>;
}) {
  const t = useMessages();
  const { locale } = useLocale();
  const { auth } = useSelectedBin();
  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const p = t.procurement;
  const c = t.common;
  const status = p.poStatus[po.status] ?? po.status;
  const [siteDraft, setSiteDraft] = useState(po.destination_site_id);
  const [changingSite, setChangingSite] = useState(false);
  const lineCount = po.lines.length;
  useEffect(() => {
    setSiteDraft(po.destination_site_id);
  }, [po.id, po.destination_site_id]);
  const editableSites = sites.filter((site) => site.is_active !== false);
  const reviewQuery = useQuery({
    queryKey: [...keys.resource("procurement-receipt-review").detail(po.id), lineCount],
    enabled: receiptBacked,
    queryFn: () => apiFetch<ReceiptReview>(`procurement/purchase-orders/${po.id}/receipt-review`),
    retry: false,
  });
  const review = receiptBacked ? (reviewQuery.data ?? null) : null;
  const hasPendingCatalog =
    review?.lines.some((line) => line.reason === "unmatched" && line.unit_cost) ?? false;
  const orderValues = sumLineValues(po.lines);
  return (
    <div className="space-y-4">
      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
        <OrderFact label={p.poNumberColumn}>
          <span className="code break-all">{po.po_number}</span>
          <AuditStamp author={po.author_display_name || po.author_email} createdAt={po.created_at} />
        </OrderFact>
        <OrderFact label={c.status}>
          <PoStatusBadge
            status={po.status}
            label={status}
            poStatusTones={poStatusTones}
            highlightMode={statusHighlightMode}
          />
        </OrderFact>
        <OrderFact label={p.supplierOption}>{supplierName ?? "—"}</OrderFact>
        <OrderFact label={p.destinationSite}>
          {po.status === "DRAFT" && !po.cancelled_at ? (
            <span className="mt-1 flex flex-wrap items-center gap-2">
              <Select
                value={siteDraft}
                disabled={changingSite || approving}
                aria-label={p.destinationSite}
                className="border border-line px-2 py-1 text-ink"
                onChange={(event) => setSiteDraft(event.target.value)}
              >
                {editableSites.map((site) => (
                  <option key={site.id} value={site.id}>
                    {locationLabel(site)}
                  </option>
                ))}
              </Select>
              <button
                type="button"
                className="min-h-8 border border-line px-2 py-1 text-xs disabled:opacity-40"
                disabled={changingSite || approving || siteDraft === po.destination_site_id}
                onClick={() => {
                  if (siteDraft === po.destination_site_id) return;
                  setChangingSite(true);
                  Promise.resolve(onDestinationSite(siteDraft))
                    .catch(() => undefined)
                    .finally(() => setChangingSite(false));
                }}
              >
                {changingSite ? p.changeOrderSiteWorking : p.changeOrderSite}
              </button>
            </span>
          ) : (
            <span title={po.status !== "DRAFT" ? p.orderSiteLockedHelp : undefined}>
              {siteName ?? "—"}
            </span>
          )}
        </OrderFact>
        <OrderFact label={p.supplierInvoiceRef}>{po.supplier_invoice_ref || "—"}</OrderFact>
        <OrderFact label={p.purchaseDate}>
          {po.status === "DRAFT" && !po.cancelled_at ? (
            <input
              key={po.invoice_date ?? "unset"}
              type="date"
              aria-label={p.purchaseDate}
              title={p.purchaseDateHelp}
              defaultValue={po.invoice_date ?? ""}
              className="border border-line px-2 py-1 text-ink"
              onChange={(event) => {
                if (event.target.value) onPurchaseDate(event.target.value);
              }}
            />
          ) : po.invoice_date ? (
            <span className="tabular-nums">{formatDate(po.invoice_date, locale)}</span>
          ) : (
            "—"
          )}
        </OrderFact>
      </dl>
      {actionError ? <ErrorPanel title={actionError.title} guidance={actionError.guidance} /> : null}
      {po.status === "DRAFT" && (po.pending_products?.length ?? 0) > 0 ? (
        <div role="status" className="vp-callout-warn px-3 py-2 text-xs text-pretty">
          <p className="font-medium text-[color:var(--warn)]">
            {p.orderApproveCreatesProducts.replace("{count}", String(po.pending_products!.length))}
          </p>
        </div>
      ) : null}
      {po.status === "DRAFT" || canCancelPo(po) ? (
        <div className="flex flex-wrap gap-2">
          {po.status === "DRAFT" ? (
            <button
              type="button"
              className="min-h-9 vp-btn-primary px-3 text-sm disabled:opacity-60"
              disabled={approving}
              aria-busy={approving}
              onClick={onApprove}
            >
              {approving ? p.approveOrderWorking : p.approveOrder}
            </button>
          ) : null}
          {canCancelPo(po) ? (
            <button
              type="button"
              className="min-h-9 border border-line px-3 text-sm text-block"
              onClick={onCancelOrder}
            >
              {p.cancelPo}
            </button>
          ) : null}
        </div>
      ) : null}
      {receiptBacked && review && review.lines.length > 0 ? (
        <section className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-medium text-ink">{p.receiptDraftLines}</h3>
            {hasPendingCatalog && po.status === "DRAFT" && onProvisionCatalog ? (
              <button
                type="button"
                className="min-h-9 border border-line px-3 text-xs text-ink"
                title={p.provisionCatalogHelp}
                onClick={onProvisionCatalog}
              >
                {p.provisionCatalogBeforeApprove}
              </button>
            ) : null}
          </div>
          <ul className="max-h-64 space-y-1 overflow-y-auto border border-line p-2">
            {review.lines.map((line, index) => (
              <li key={`${line.description}-${index}`} className="text-xs">
                <span className="font-medium">{line.description}</span>
                {" · "}
                <span className="font-mono">{trimQty(line.quantity)}</span>
                {" · "}
                {line.reason === "included"
                  ? p.receiptDraftIncluded
                  : line.reason === "staged_new_product"
                    ? p.receiptDraftStagedNewProduct
                    : line.reason === "no_price"
                      ? p.receiptDraftNoPrice
                      : p.receiptDraftUnmatched}
              </li>
            ))}
          </ul>
          {hasPendingCatalog ? <p className="text-xs text-ink-muted">{p.orderPendingCatalogHint}</p> : null}
        </section>
      ) : null}
      {(po.pending_products?.length ?? 0) > 0 ? (
        <section className="space-y-2">
          <h3 className="text-sm font-medium text-ink">{p.orderPendingNewProductsHeading}</h3>
          <ul className="divide-y divide-line/70 border border-line/80">
            {po.pending_products!.map((prop) => (
              <li key={prop.id} className="flex items-start justify-between gap-3 px-3 py-2 text-xs">
                <div className="min-w-0 text-ink">
                  <p className="flex flex-wrap items-center gap-1.5 font-medium break-words">
                    <span>{prop.name}</span>
                    <span className="vp-badge-warn">{p.orderPendingNewProductBadge}</span>
                    {prop.requires_vfd ? (
                      <span className="vp-badge-decision">VFD</span>
                    ) : null}
                  </p>
                  <p className="text-ink-muted">
                    <span className="font-mono">
                      {trimQty(prop.qty_ordered)} {prop.qty_uom}
                    </span>
                    {Number(prop.unit_cost) > 0
                      ? ` × ${formatMoney(Number(prop.unit_cost), prop.currency)}`
                      : ""}
                    {` · ${prop.item_class}`}
                  </p>
                </div>
                <span className="shrink-0 font-mono text-ink tabular-nums">
                  {formatMoney(Number(prop.qty_ordered) * Number(prop.unit_cost), prop.currency)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <section className="space-y-2">
        <h3 className="text-sm font-medium text-ink">{p.linesColumn}</h3>
        {po.lines.length === 0 ? (
          <p className="text-xs text-ink-muted">{p.linesCount.replace("{count}", "0")}</p>
        ) : (
          <ul className="divide-y divide-line/70 border border-line/80">
            {po.lines.map((line) => {
              const item = itemById[line.item_id];
              const total = lineValue(line);
              return (
                <li key={line.line_id} className="flex items-start justify-between gap-3 px-3 py-2 text-xs">
                  <div className={`min-w-0 ${line.cancelled_at ? "text-ink-muted line-through" : "text-ink"}`}>
                    <p className="font-medium break-words">{item?.name ?? line.item_id.slice(0, 8)}</p>
                    <p className="text-ink-muted">
                      <span className="font-mono">{item?.code ?? ""}</span>
                      {item?.code ? " · " : ""}
                      <span className="font-mono">
                        {trimQty(line.qty_received)}/{trimQty(line.qty_ordered)}
                      </span>{" "}
                      {line.qty_uom}
                      {line.unit_cost ? ` × ${formatMoney(Number(line.unit_cost), line.currency)}` : ""}
                      {` · ${line.cancelled_at ? c.cancelled : (p.lineStatus[line.line_status] ?? line.line_status)}`}
                    </p>
                    {ledgerEnabled && (line.receipts?.length ?? 0) > 0 ? (
                      <ul className="mt-2 space-y-1 border-t border-line/60 pt-2 text-ink-muted">
                        {line.receipts!.map((receipt) => (
                          <li key={receipt.receipt_id} className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                            <span className="font-mono tabular-nums">
                              {trimQty(receipt.quantity)} {receipt.qty_uom}
                            </span>
                            <span>·</span>
                            <span className="tabular-nums">{formatDate(receipt.received_at, locale)}</span>
                            {receipt.input_transaction_id ? (
                              <>
                                <span>·</span>
                                {receipt.already_corrected ? (
                                  <span className="text-block">{p.ledgerReceiptCorrected}</span>
                                ) : (
                                  <Link
                                    href={`/ledger?txn=${encodeURIComponent(receipt.input_transaction_id)}`}
                                    className="underline text-teal-deep underline-offset-2"
                                  >
                                    {p.openLedgerCorrection}
                                  </Link>
                                )}
                              </>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-1">
                    {total !== null ? (
                      <span className="font-mono text-ink">{formatMoney(total, line.currency)}</span>
                    ) : null}
                    {!line.cancelled_at && po.status === "DRAFT" ? (
                      <button
                        type="button"
                        className="underline text-block underline-offset-2"
                        onClick={() => onCancelLine(line.line_id)}
                      >
                        {p.cancelLine}
                      </button>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
      {orderValues.length > 0 || (review && review.totals.length > 0) ? (
        <section className="space-y-2">
          <h3 className="text-sm font-medium text-ink">{p.receiptIntakeTotals}</h3>
          <dl className="space-y-1 border border-line/80 px-3 py-2 text-sm">
            {orderValues.map(([currency, amount]) => (
              <div key={currency} className="flex items-baseline justify-between gap-3">
                <dt className="text-ink-muted">{p.orderLinesValue}</dt>
                <dd className="font-mono font-medium text-ink">{formatMoney(amount, currency)}</dd>
              </div>
            ))}
            {review && review.totals.length > 0 ? (
              <>
                <p className="pt-1 text-xs text-ink-muted">{p.orderReceiptTotals}</p>
                {review.totals.map((total, index) => (
                  <div key={`${total.label}-${index}`} className="flex items-baseline justify-between gap-3">
                    <dt className="text-ink-muted">{total.label}</dt>
                    <dd className="font-mono text-ink">{total.amount_text}</dd>
                  </div>
                ))}
              </>
            ) : null}
          </dl>
        </section>
      ) : null}
      <PoReceipts purchaseOrderId={po.id} onError={onError} />
    </div>
  );
}

function siteForBin(sites: SiteNode[], binId: string | null): SiteNode | null {
  if (!binId) return null;
  for (const site of sites) {
    for (const barn of site.barns) {
      for (const pen of barn.pens) {
        if (pen.bins.some((bin) => bin.id === binId)) return site;
      }
    }
  }
  return null;
}

type ReferenceProduct = {
  id: string;
  code: string;
  name: string;
  item_class: string;
  base_uom: string;
  is_active: boolean;
};

function productOptionLabel(product: ReferenceProduct): string {
  const bits = [product.item_class, product.base_uom].filter(Boolean);
  const suffix = bits.length > 0 ? ` (${bits.join(" · ")})` : "";
  return `${product.code} — ${product.name}${suffix}`;
}

/** Prefer supplier-matched SKUs for the requested product; allow other product matches. */
function itemsForRequestedProduct(
  items: InventoryItem[],
  productId: string,
  supplierId: string,
): InventoryItem[] {
  return items
    .filter(
      (item) =>
        item.is_active &&
        item.reference_product_id === productId &&
        (!item.supplier_id || !supplierId || item.supplier_id === supplierId),
    )
    .sort((a, b) => {
      const aRank = a.supplier_id && a.supplier_id === supplierId ? 0 : 1;
      const bRank = b.supplier_id && b.supplier_id === supplierId ? 0 : 1;
      if (aRank !== bRank) return aRank - bRank;
      return a.code.localeCompare(b.code);
    });
}

type Supplier = { id: string; code: string; name: string };

type PurchaseOrderLineReceipt = {
  receipt_id: string;
  quantity: string;
  qty_uom: string;
  received_at: string;
  input_transaction_id: string | null;
  already_corrected: boolean;
};

type PurchaseOrderLine = {
  line_id: string;
  line_number: number;
  item_id: string;
  qty_ordered: string;
  qty_uom: string;
  unit_cost: string;
  currency: string;
  qty_received: string;
  line_status: string;
  cancelled_at: string | null;
  receipts?: PurchaseOrderLineReceipt[];
};

type PurchaseOrderSummary = {
  id: string;
  po_number: string;
  status: string;
  supplier_id: string;
  destination_site_id: string;
  confirmed_at?: string | null;
  /** Present when the list API includes it; used until detail lines hydrate. */
  line_count?: number | null;
  /** Set when list is called with ``include_lines=true``. */
  lines?: PurchaseOrderLine[] | null;
  supplier_invoice_ref?: string | null;
  cancelled_at?: string | null;
  created_at?: string | null;
  invoice_date?: string | null;
  author_display_name?: string | null;
  author_email?: string | null;
  receipt_filename?: string | null;
};

type PendingProductProposal = {
  id: string;
  receipt_import_id: string;
  line_index: number;
  raw_text: string;
  name: string;
  item_class: string;
  base_uom: string;
  requires_vfd: boolean;
  qty_ordered: string;
  qty_uom: string;
  unit_cost: string;
  currency: string;
  status: string;
};

type PurchaseOrderDetail = PurchaseOrderSummary & {
  confirmed_at: string | null;
  lines: PurchaseOrderLine[];
  pending_products?: PendingProductProposal[];
  /** False until list embed or detail GET hydrates lines. */
  linesLoaded: boolean;
};

function summaryAsOrder(summary: PurchaseOrderSummary): PurchaseOrderDetail {
  const embedded = summary.lines ?? null;
  return {
    ...summary,
    confirmed_at: summary.confirmed_at ?? null,
    lines: embedded ?? [],
    linesLoaded: Array.isArray(embedded),
  };
}

function mergeSummaryOntoOrder(
  previous: PurchaseOrderDetail | undefined,
  summary: PurchaseOrderSummary,
): PurchaseOrderDetail {
  const embedded = summary.lines ?? null;
  if (Array.isArray(embedded)) {
    return {
      ...previous,
      ...summary,
      confirmed_at: summary.confirmed_at ?? previous?.confirmed_at ?? null,
      lines: embedded,
      pending_products: previous?.pending_products,
      linesLoaded: true,
    };
  }
  if (previous?.linesLoaded) {
    return {
      ...previous,
      ...summary,
      confirmed_at: summary.confirmed_at ?? previous.confirmed_at ?? null,
      lines: previous.lines,
      pending_products: previous.pending_products,
      linesLoaded: true,
    };
  }
  return summaryAsOrder(summary);
}

type PurchaseRequestLine = {
  line_id: string;
  line_number: number;
  reference_product_id: string;
  item_id?: string | null;
  qty_requested: string;
  qty_uom: string;
};

type PurchaseRequest = {
  id: string;
  destination_site_id: string;
  status: string;
  version: number;
  note: string | null;
  purchase_order_id: string | null;
  created_at?: string | null;
  author_display_name?: string | null;
  author_email?: string | null;
  lines: PurchaseRequestLine[];
};

type Tab = "orders" | "requests" | "receive";
type PanelMode = "create" | "browse";
type RequestFilter = "draft" | "approved" | "closed";

function resolveTab(raw: string | null): Tab {
  if (raw === "receive") return "receive";
  if (raw === "requests") return "requests";
  return "orders";
}

function resolvePanelMode(raw: string | null): PanelMode {
  return raw === "create" ? "create" : "browse";
}

function resolveRequestFilter(raw: string | null): RequestFilter {
  if (raw === "approved" || raw === "closed") return raw;
  return "draft";
}

function canCancelPo(po: PurchaseOrderDetail): boolean {
  if (po.cancelled_at) return false;
  if (po.status !== "DRAFT" && po.status !== "CONFIRMED") return false;
  return (po.lines ?? []).every((line) => {
    const received = Number(line.qty_received);
    return !Number.isFinite(received) || received <= 0;
  });
}

function canOpenLedgerCorrection(po: PurchaseOrderDetail): boolean {
  if (po.cancelled_at) return false;
  return po.status === "CONFIRMED" || po.status === "FULLY_RECEIVED";
}

function ledgerCorrectionHref(po: PurchaseOrderDetail): string {
  const q = isShaPoNumber(po.po_number) ? po.id : po.po_number;
  return `/ledger?tab=purchase_orders&q=${encodeURIComponent(q)}`;
}

function isShaPoNumber(value: string | null | undefined): boolean {
  return typeof value === "string" && value.length === 64 && /^[a-f0-9]+$/i.test(value);
}

function tagsForOrder(
  po: Pick<PurchaseOrderDetail, "lines">,
  itemById: Record<string, InventoryItem>,
): string[] {
  return uniqueSortedTags((po.lines ?? []).map((line) => itemById[line.item_id]?.tags));
}

export default function ProcurementClient() {
  const t = useMessages();
  const { locale } = useLocale();
  const c = t.common;
  const p = t.procurement;
  const router = useRouter();
  const searchParams = useSearchParams();
  const tab = resolveTab(searchParams.get("tab"));
  const ordersMode = resolvePanelMode(searchParams.get("orders"));
  const requestsMode = resolvePanelMode(searchParams.get("requests"));
  const receiveMode = resolvePanelMode(searchParams.get("receive"));
  const requestFilter = resolveRequestFilter(searchParams.get("pr_status"));
  const { selectedBinId, sites, auth, settings } = useSelectedBin();
  const statusHighlightMode = useMemo(
    () => normalizeProcurementStatusHighlightMode(settings.procurement_status_highlight_mode),
    [settings.procurement_status_highlight_mode],
  );
  const poStatusTones = useMemo(
    () => mergePoStatusTones(settings.po_status_tones),
    [settings.po_status_tones],
  );
  const destinationSite = useMemo(
    () => siteForBin(sites, selectedBinId),
    [sites, selectedBinId],
  );
  const siteId = destinationSite?.id ?? null;
  const requestsEnabled = settings.procurement_requests_enabled !== false;
  const ordersEnabled = settings.procurement_orders_enabled !== false;
  const receiveEnabled = settings.procurement_receive_enabled !== false;
  const canRaiseRequests = hasPermission(auth, "procurement.requests", siteId);
  const canApprove = hasPermission(auth, "procurement.approve", siteId);
  const canOrders = ordersEnabled && hasPermission(auth, "procurement.orders", siteId);
  const canReceive = receiveEnabled && hasPermission(auth, "procurement.receive", siteId);
  const canConvert = canOrders;
  const canRequestsTab =
    requestsEnabled && (canRaiseRequests || canApprove || canOrders);

  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const queryClient = useQueryClient();
  const ordersResource = useMemo(() => keys.resource("procurement-orders"), [keys]);
  const catalogResource = useMemo(() => keys.resource("procurement-catalog"), [keys]);
  const requestsResource = useMemo(() => keys.resource("procurement-requests"), [keys]);
  const orderDetailResource = useMemo(() => keys.resource("procurement-order-detail"), [keys]);
  const orderDetailKey = useCallback(
    (poId: string, pendingProducts: boolean) =>
      [...orderDetailResource.detail(poId), { pendingProducts }] as const,
    [orderDetailResource],
  );
  const ordersLoadEnabled = ordersEnabled || receiveEnabled;

  const ordersQuery = useQuery({
    queryKey: ordersResource.list({ limit: 50, includeLines: true }),
    queryFn: async ({ signal }) => {
      const poList = await apiFetch<{ items: PurchaseOrderSummary[] }>(
        "procurement/purchase-orders",
        {
          signal,
          // Lines already selectinloaded server-side for status/line_count — embed them
          // so receive tab needs no per-PO detail fan-out.
          searchParams: { limit: "50", include_lines: "true" },
        },
      );
      return poList.items ?? [];
    },
    enabled: ordersLoadEnabled,
    placeholderData: keepPreviousData,
  });
  const catalogQuery = useQuery({
    queryKey: catalogResource.list(),
    queryFn: async () => {
      const [suppliers, items, prod] = await Promise.all([
        getSuppliers(),
        getInventoryItems(),
        getReferenceProducts(),
      ]);
      const products: ReferenceProduct[] = prod.map((row) => ({
        id: row.id,
        code: row.code,
        name: row.name,
        item_class: row.item_class ?? "",
        base_uom: row.base_uom,
        is_active: row.is_active !== false,
      }));
      return { suppliers, items, products };
    },
    enabled: ordersLoadEnabled,
    placeholderData: keepPreviousData,
  });
  const requestsQuery = useQuery({
    queryKey: requestsResource.list({ status: requestFilter }),
    queryFn: async ({ signal }) => {
      if (requestFilter === "closed") {
        const batches = await Promise.all(
          ["rejected", "cancelled", "converted"].map((status) =>
            apiFetch<{ items: PurchaseRequest[] }>("purchase-requests", {
              signal,
              searchParams: { status, limit: "50" },
            }),
          ),
        );
        const merged = batches.flatMap((body) => body.items ?? []);
        merged.sort((a, b) => a.id.localeCompare(b.id));
        return merged;
      }
      const body = await apiFetch<{ items: PurchaseRequest[] }>("purchase-requests", {
        signal,
        searchParams: { status: requestFilter, limit: "50" },
      });
      return body.items ?? [];
    },
    enabled: requestsEnabled,
    placeholderData: keepPreviousData,
  });
  /** Hydrated order details (lines / pending products) layered over the list summaries. */
  const [orderDetails, setOrderDetails] = useState<Record<string, PurchaseOrderDetail>>({});
  const orders = useMemo<PurchaseOrderDetail[]>(() => {
    const summaries = ordersQuery.data ?? [];
    const listed = new Set(summaries.map((summary) => summary.id));
    // Details opened outside the (limited) list page stay available, newest first as before.
    const extras = Object.values(orderDetails).filter((detail) => !listed.has(detail.id));
    return [
      ...extras,
      ...summaries.map((summary) => mergeSummaryOntoOrder(orderDetails[summary.id], summary)),
    ];
  }, [ordersQuery.data, orderDetails]);
  const requests = useMemo(() => requestsQuery.data ?? [], [requestsQuery.data]);
  const suppliers = useMemo<Supplier[]>(
    () => catalogQuery.data?.suppliers ?? [],
    [catalogQuery.data],
  );
  const items = useMemo<InventoryItem[]>(() => catalogQuery.data?.items ?? [], [catalogQuery.data]);
  const products = useMemo<ReferenceProduct[]>(
    () => catalogQuery.data?.products ?? [],
    [catalogQuery.data],
  );
  const listRefreshing = ordersQuery.isFetching || catalogQuery.isFetching;
  const createPoMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, unknown>, { id: string }>((body, idempotencyKey) =>
      apiFetch<{ id: string }>("procurement/purchase-orders", { method: "POST", idempotencyKey, body }),
    ),
  });
  const convertRequestMutation = useMutation({
    mutationFn: idempotentMutation<
      { requestId: string; body: Record<string, unknown> },
      { purchase_order_id: string | null }
    >(({ requestId, body }, idempotencyKey) =>
      apiFetch<{ purchase_order_id: string | null }>(`purchase-requests/${requestId}/convert`, {
        method: "POST",
        idempotencyKey,
        body,
      }),
    ),
  });
  const receiveLineMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, unknown>, { input_transaction_id: string }>(
      (body, idempotencyKey) =>
        apiFetch<{ input_transaction_id: string }>("procurement/receive-line", {
          method: "POST",
          idempotencyKey,
          body,
        }),
    ),
  });
  const writeProcurementMutation = useMutation({
    mutationFn: idempotentMutation<
      { path: string; method: "POST" | "PATCH"; body: Record<string, unknown> },
      unknown
    >(({ path, method, body }, idempotencyKey) => apiFetch(path, { method, idempotencyKey, body })),
  });
  const nextPoLineSeq = useRef(1);
  const [poLines, setPoLines] = useState<PoLineDraft[]>(() => [createEmptyPoLine("1")]);
  const [requestProductId, setRequestProductId] = useState("");
  const [receiveLineId, setReceiveLineId] = useState("");
  const [convertingId, setConvertingId] = useState<string | null>(null);
  const [convertSupplierId, setConvertSupplierId] = useState("");
  const [convertItemByLine, setConvertItemByLine] = useState<Record<number, string>>({});
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [openOrderId, setOpenOrderId] = useState<string | null>(null);
  const closeOrderDetail = useCallback(() => {
    setOpenOrderId(null);
    if (!searchParams.get("po_id")) return;
    const params = new URLSearchParams(searchParams.toString());
    params.delete("po_id");
    const qs = params.toString();
    router.replace(qs ? `/procurement?${qs}` : "/procurement");
  }, [router, searchParams]);
  const [catalogBusy, setCatalogBusy] = useState(false);
  const [approving, setApproving] = useState(false);
  const [receiveHydrating, setReceiveHydrating] = useState(false);

  const itemById = useMemo(() => {
    const map: Record<string, InventoryItem> = {};
    for (const item of items) map[item.id] = item;
    return map;
  }, [items]);
  const supplierById = useMemo(() => {
    const map: Record<string, Supplier> = {};
    for (const supplier of suppliers) map[supplier.id] = supplier;
    return map;
  }, [suppliers]);
  const openOrder = orders.find((po) => po.id === openOrderId) ?? null;
  const openOrderSite = openOrder
    ? (sites.find((item) => item.id === openOrder.destination_site_id) ?? null)
    : null;

  const catalogTagOptions = useMemo(
    () => uniqueSortedTags(items.map((item) => item.tags)),
    [items],
  );
  const orderColumns = useMemo<TableColumnDef[]>(
    () => [
      { id: "number", label: p.poNumberColumn, defaultOrder: 0, dataType: "text" },
      { id: "receipt", label: p.poReceiptFile, defaultOrder: 1, dataType: "text" },
      {
        id: "status",
        label: c.status,
        defaultOrder: 2,
        dataType: "select",
        filterOptions: PO_HEADER_STATUSES.map((status) => ({
          value: status,
          label: p.poStatus[status] ?? status,
        })),
      },
      { id: "invoice", label: p.supplierInvoiceRef, defaultOrder: 3, dataType: "text" },
      { id: "date", label: p.purchaseDate, defaultOrder: 4, dataType: "date" },
      { id: "lines", label: p.linesColumn, defaultOrder: 5, dataType: "number" },
      productTagsFilterColumn(t.catalog.tags, catalogTagOptions, { defaultOrder: 6 }),
      { id: "actions", label: "", pinned: "last", sortable: false, filterable: false },
    ],
    [
      c.status,
      catalogTagOptions,
      p.linesColumn,
      p.poNumberColumn,
      p.poReceiptFile,
      p.poStatus,
      p.purchaseDate,
      p.supplierInvoiceRef,
      t.catalog.tags,
    ],
  );
  const orderPrefs = useTablePrefs("procurement.orders", orderColumns, {
    userId: auth.user_id,
  });
  const orderSeed = useMemo(
    () => ({
      itemId: searchParams.get("item_id"),
      siteId: searchParams.get("site_id"),
      supplierId: searchParams.get("supplier_id"),
      status: searchParams.get("status"),
    }),
    [searchParams],
  );
  const sortedOrders = useMemo(
    () =>
      orderPrefs.filterAndSortRows(
        orders,
        (po, columnId) => {
          switch (columnId) {
            case "number":
              return po.po_number;
            case "receipt":
              return po.receipt_filename ?? "";
            case "status":
              return p.poStatus[po.status] ?? po.status;
            case "invoice":
              return po.supplier_invoice_ref ?? "";
            case "date":
              return po.invoice_date ?? "";
            case "lines":
              return po.lines.length;
            case "tags":
              return tagsForOrder(po, itemById).join(", ");
            default:
              return "";
          }
        },
        (po, columnId) => {
          switch (columnId) {
            case "number":
              return po.po_number;
            case "receipt":
              return po.receipt_filename ?? "";
            case "status":
              return po.status;
            case "invoice":
              return po.supplier_invoice_ref ?? "";
            case "date":
              return po.invoice_date ?? null;
            case "lines":
              return po.lines.length;
            case "tags":
              return tagsForOrder(po, itemById);
            default:
              return "";
          }
        },
      ),
    [itemById, orderPrefs, orders, p.poStatus],
  );
  const visibleOrders = useMemo(
    () =>
      sortedOrders.filter((po) => {
        if (orderSeed.itemId && !(po.lines ?? []).some((line) => line.item_id === orderSeed.itemId)) return false;
        if (orderSeed.siteId && po.destination_site_id !== orderSeed.siteId) return false;
        if (orderSeed.supplierId && po.supplier_id !== orderSeed.supplierId) return false;
        if (!orderSeed.status) return true;
        const wanted = orderSeed.status.split(",").map((part) => part.trim()).filter(Boolean);
        const open = !po.cancelled_at && po.status !== "CANCELLED" && po.status !== "FULLY_RECEIVED";
        return wanted.some((part) => (part === "open" ? open : part === po.status));
      }),
    [orderSeed, sortedOrders],
  );
  const orderPaging = usePagedList(visibleOrders, orderPrefs.pageSize);

  const productById = useMemo(() => {
    const map: Record<string, ReferenceProduct> = {};
    for (const product of products) map[product.id] = product;
    return map;
  }, [products]);

  const activeProducts = useMemo(
    () => products.filter((product) => product.is_active),
    [products],
  );

  const requestProduct = requestProductId ? productById[requestProductId] : undefined;

  const receivableLines = useMemo(() => {
    return orders.flatMap((po) =>
      (po.lines ?? [])
        .filter((line) => !line.cancelled_at && Boolean(po.confirmed_at))
        .map((line) => ({
          po,
          line,
          label: `${po.po_number} L${line.line_number} · ${itemById[line.item_id]?.code ?? line.item_id.slice(0, 8)} · ${line.qty_received}/${line.qty_ordered}`,
        })),
    );
  }, [orders, itemById]);

  const search = searchParams.toString();
  useEffect(() => {
    const allowed = (["requests", "orders", "receive"] as const).filter((name) => {
      if (name === "requests") return canRequestsTab;
      if (name === "orders") return canOrders;
      return canReceive;
    });
    if (allowed.length === 0 || allowed.includes(tab)) return;
    const next = allowed[0];
    const params = new URLSearchParams(search);
    if (next === "orders") params.delete("tab");
    else params.set("tab", next);
    const qs = params.toString();
    router.replace(qs ? `/procurement?${qs}` : "/procurement");
  }, [canRequestsTab, canOrders, canReceive, tab, router, search]);

  function setTab(next: Tab) {
    const params = new URLSearchParams(searchParams.toString());
    if (next === "orders") params.delete("tab");
    else params.set("tab", next);
    if (next !== "orders") params.delete("orders");
    if (next !== "requests") {
      params.delete("requests");
      params.delete("pr_status");
    }
    if (next !== "receive") params.delete("receive");
    const qs = params.toString();
    router.replace(qs ? `/procurement?${qs}` : "/procurement");
    setError(null);
    setMessage(null);
    setConvertingId(null);
  }

  function setOrdersMode(next: PanelMode) {
    const params = new URLSearchParams(searchParams.toString());
    params.delete("tab");
    params.delete("requests");
    params.delete("receive");
    params.delete("pr_status");
    if (next === "browse") params.delete("orders");
    else params.set("orders", "create");
    const qs = params.toString();
    router.replace(qs ? `/procurement?${qs}` : "/procurement");
    setError(null);
    setMessage(null);
  }

  function setRequestsMode(next: PanelMode) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("tab", "requests");
    params.delete("orders");
    params.delete("receive");
    if (next === "browse") params.delete("requests");
    else params.set("requests", "create");
    const qs = params.toString();
    router.replace(qs ? `/procurement?${qs}` : "/procurement");
    setError(null);
    setMessage(null);
    setConvertingId(null);
  }

  function setReceiveMode(next: PanelMode) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("tab", "receive");
    params.delete("orders");
    params.delete("requests");
    params.delete("pr_status");
    if (next === "browse") params.delete("receive");
    else params.set("receive", "create");
    const qs = params.toString();
    router.replace(qs ? `/procurement?${qs}` : "/procurement");
    setError(null);
    setMessage(null);
  }

  function setRequestFilter(next: RequestFilter) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("tab", "requests");
    params.delete("orders");
    params.delete("receive");
    params.delete("requests");
    if (next === "draft") params.delete("pr_status");
    else params.set("pr_status", next);
    router.replace(`/procurement?${params.toString()}`);
    setError(null);
    setMessage(null);
    setConvertingId(null);
  }

  /** Mark order list + catalog reference data stale; active queries refetch (list is header-only, no N+1). */
  const reloadOrdersAndCatalog = useCallback(async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ordersResource.all }),
      queryClient.invalidateQueries({ queryKey: catalogResource.all }),
    ]);
  }, [queryClient, ordersResource, catalogResource]);

  const mergeOrderDetail = useCallback((detail: PurchaseOrderDetail) => {
    const hydrated = { ...detail, linesLoaded: true, lines: detail.lines ?? [] };
    setOrderDetails((prev) => ({ ...prev, [detail.id]: hydrated }));
  }, []);

  const loadOrderDetail = useCallback(
    async (poId: string, opts?: { bypassCache?: boolean }): Promise<PurchaseOrderDetail | null> => {
      const bypassCache = Boolean(opts?.bypassCache);
      const detail = await queryClient.fetchQuery({
        queryKey: orderDetailKey(poId, bypassCache),
        queryFn: ({ signal }) =>
          apiFetch<PurchaseOrderDetail>(`procurement/purchase-orders/${poId}`, {
            signal,
            bypassCache,
          }),
        ...(bypassCache ? { staleTime: 0 } : {}),
      });
      const hydrated = { ...detail, linesLoaded: true, lines: detail.lines ?? [] };
      mergeOrderDetail(hydrated);
      return hydrated;
    },
    [queryClient, orderDetailKey, mergeOrderDetail],
  );

  /** After a PO mutation: refresh list headers, then re-hydrate the affected order (bypass GET TTL). */
  async function refreshAffectedPo(poId: string) {
    await reloadOrdersAndCatalog();
    await loadOrderDetail(poId, { bypassCache: true });
  }

  function openConvert(req: PurchaseRequest) {
    setConvertingId((cur) => {
      if (cur === req.id) {
        setConvertSupplierId("");
        setConvertItemByLine({});
        return null;
      }
      setConvertSupplierId("");
      setConvertItemByLine({});
      return req.id;
    });
  }

  function onConvertSupplierChange(req: PurchaseRequest, supplierId: string) {
    setConvertSupplierId(supplierId);
    const next: Record<number, string> = {};
    for (const line of req.lines) {
      const suggested = itemsForRequestedProduct(items, line.reference_product_id, supplierId);
      const preferred =
        (line.item_id && suggested.some((item) => item.id === line.item_id) && line.item_id) ||
        suggested[0]?.id ||
        "";
      next[line.line_number] = preferred;
    }
    setConvertItemByLine(next);
  }

  const reloadRequests = useCallback(
    () => queryClient.invalidateQueries({ queryKey: requestsResource.all }),
    [queryClient, requestsResource],
  );

  async function reload() {
    await Promise.all([
      ordersLoadEnabled ? reloadOrdersAndCatalog() : Promise.resolve(),
      requestsEnabled ? reloadRequests() : Promise.resolve(),
    ]);
  }

  // Surface list / reference-data load failures (previously caught around the manual reloads).
  useEffect(() => {
    const loadError = ordersQuery.error ?? catalogQuery.error ?? requestsQuery.error;
    if (loadError) setError(formatApiError(loadError));
  }, [ordersQuery.error, catalogQuery.error, requestsQuery.error]);

  // Deep-link: /procurement?tab=orders&po_id=<uuid> opens that order detail.
  useEffect(() => {
    const poId = searchParams.get("po_id")?.trim();
    if (!poId) return;
    if (tab !== "orders") {
      const params = new URLSearchParams(searchParams.toString());
      params.set("tab", "orders");
      router.replace(`/procurement?${params.toString()}`);
      return;
    }
    setOpenOrderId(poId);
  }, [searchParams, tab, router]);

  // Lazy-load lines (and pending staged products for draft receipt-backed POs) when the detail dialog opens.
  const openCurrent = openOrderId ? orders.find((row) => row.id === openOrderId) : undefined;
  const needsPendingProducts =
    openCurrent?.status === "DRAFT" &&
    isShaPoNumber(openCurrent.po_number) &&
    openCurrent.pending_products === undefined;
  const needsOpenDetail =
    Boolean(openOrderId) && !(openCurrent?.linesLoaded && !needsPendingProducts);
  const openDetailQuery = useQuery({
    queryKey: orderDetailKey(openOrderId ?? "", needsPendingProducts),
    queryFn: ({ signal }) =>
      apiFetch<PurchaseOrderDetail>(`procurement/purchase-orders/${openOrderId}`, {
        signal,
        bypassCache: needsPendingProducts,
      }),
    enabled: needsOpenDetail,
  });
  const openDetailData = openDetailQuery.data;
  const openDetailError = openDetailQuery.error;
  useEffect(() => {
    if (openDetailData) mergeOrderDetail(openDetailData);
  }, [openDetailData, mergeOrderDetail]);
  useEffect(() => {
    if (!openDetailError) return;
    setError(formatApiError(openDetailError));
    setOpenOrderId(null);
  }, [openDetailError]);

  // List embeds lines (include_lines); keep a tiny fallback pool if a row somehow lacks them.
  useEffect(() => {
    if (tab !== "receive" || !canReceive) {
      setReceiveHydrating(false);
      return;
    }
    const pending = orders.filter((po) => po.confirmed_at && !po.cancelled_at && !po.linesLoaded);
    if (pending.length === 0) {
      setReceiveHydrating(false);
      return;
    }
    let cancelled = false;
    setReceiveHydrating(true);
    void mapPoolSettled(pending, 4, async (po) => {
      if (cancelled) return;
      await loadOrderDetail(po.id);
    })
      .then((results) => {
        if (cancelled) return;
        const firstReject = results.find((r) => r.status === "rejected");
        if (firstReject && firstReject.status === "rejected") {
          setError(formatApiError(firstReject.reason));
        }
      })
      .finally(() => {
        if (!cancelled) setReceiveHydrating(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- hydrate when receive tab or pending set changes
  }, [
    tab,
    canReceive,
    loadOrderDetail,
    orders
      .filter((po) => po.confirmed_at && !po.cancelled_at && !po.linesLoaded)
      .map((po) => po.id)
      .join(","),
  ]);

  function selectedReceipts(form: FormData): File[] {
    return form.getAll("receipts").filter((entry): entry is File => entry instanceof File && entry.size > 0);
  }

  function receiptsWithinLimit(files: File[]): boolean {
    const tooLarge = oversizedReceipt(files);
    if (!tooLarge) return true;
    setError({ title: p.receipts, guidance: p.receiptTooLarge.replace("{name}", tooLarge.name) });
    return false;
  }

  async function attachAfterSave(purchaseOrderId: string, files: File[]) {
    if (files.length === 0) return;
    try {
      await uploadReceipts(purchaseOrderId, files);
      setMessage(p.receiptsUploaded.replace("{count}", String(files.length)));
    } catch (err) {
      setError({
        title: formatApiError(err).title,
        guidance: `${p.receiptUploadFailedAfterCreate} ${formatApiError(err).guidance}`.trim(),
      });
    }
  }

  function updatePoLine(key: string, patch: Partial<PoLineDraft>) {
    setPoLines((prev) =>
      prev.map((row) => {
        if (row.key !== key) return row;
        const next = { ...row, ...patch };
        if (patch.item_id !== undefined && patch.item_id !== row.item_id) {
          return applyItemDefaultsToPoLine(next, itemById[patch.item_id]);
        }
        return next;
      }),
    );
  }

  async function createPo(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!destinationSite) {
      setError({
        title: c.binRequiredTitle,
        guidance: p.destinationSiteRequiredGuidance,
      });
      return;
    }
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const receiptFiles = selectedReceipts(form);
    if (!receiptsWithinLimit(receiptFiles)) return;
    try {
      const created = await createPoMutation.mutateAsync({
        supplier_id: String(form.get("supplier_id")),
        destination_site_id: destinationSite.id,
        po_number: String(form.get("po_number")),
        supplier_invoice_ref: String(form.get("supplier_invoice_ref") || "").trim() || null,
        lines: serializePoLineDrafts(poLines),
      });
      formEl.reset();
      nextPoLineSeq.current += 1;
      setPoLines([createEmptyPoLine(String(nextPoLineSeq.current))]);
      setMessage(p.poCreated);
      await attachAfterSave(created.id, receiptFiles);
      await reload();
      setOrdersMode("browse");
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function createRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!destinationSite) {
      setError({
        title: c.binRequiredTitle,
        guidance: p.destinationSiteRequiredRequestGuidance,
      });
      return;
    }
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const productId = String(form.get("reference_product_id"));
    const product = productById[productId];
    if (!product?.base_uom) {
      setError({
        title: p.productOption,
        guidance: p.uomFromProductHelp,
      });
      return;
    }
    try {
      await writeProcurementMutation.mutateAsync({
        path: "purchase-requests",
        method: "POST",
        body: {
          destination_site_id: destinationSite.id,
          note: String(form.get("note") || "").trim() || null,
          lines: [
            {
              reference_product_id: productId,
              qty_requested: String(form.get("qty_requested")),
              qty_uom: product.base_uom,
              line_number: 1,
            },
          ],
        },
      });
      formEl.reset();
      setRequestProductId("");
      setMessage(p.requestCreated);
      setRequestsMode("browse");
      setRequestFilter("draft");
      await reloadRequests();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function decideRequest(id: string, version: number, action: "approve" | "reject") {
    setError(null);
    try {
      await writeProcurementMutation.mutateAsync({
        path: `purchase-requests/${id}/${action}`,
        method: "POST",
        body: {
          expected_version: version,
        },
      });
      setMessage(action === "approve" ? p.requestApproved : p.requestRejected);
      await reloadRequests();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "STALE_VERSION") {
        setError(formatApiError(err));
        await reloadRequests();
        return;
      }
      setError(formatApiError(err));
    }
  }

  async function cancelRequest(id: string, version: number) {
    setError(null);
    try {
      await writeProcurementMutation.mutateAsync({
        path: `purchase-requests/${id}/cancel`,
        method: "POST",
        body: {
          expected_version: version,
        },
      });
      setMessage(p.requestCancelled);
      await reloadRequests();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "STALE_VERSION") {
        setError(formatApiError(err));
        await reloadRequests();
        return;
      }
      setError(formatApiError(err));
    }
  }

  async function convertRequest(event: FormEvent<HTMLFormElement>, req: PurchaseRequest) {
    event.preventDefault();
    setError(null);
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const currency = String(form.get("currency") || "USD");
    const supplierId = String(form.get("supplier_id") || convertSupplierId);
    const receiptFiles = selectedReceipts(form);
    if (!receiptsWithinLimit(receiptFiles)) return;
    for (const line of req.lines) {
      if (!convertItemByLine[line.line_number]) {
        setError({
          title: p.convertItemLabel,
          guidance: p.convertItemRequiredHelp,
        });
        return;
      }
    }
    try {
      const converted = await convertRequestMutation.mutateAsync({
        requestId: req.id,
        body: {
          expected_version: req.version,
          supplier_id: supplierId,
          po_number: String(form.get("po_number")),
          supplier_invoice_ref: String(form.get("supplier_invoice_ref") || "").trim() || null,
          line_pricing: req.lines.map((line) => ({
            item_id: convertItemByLine[line.line_number],
            line_number: line.line_number,
            unit_cost: String(form.get(`unit_cost_${line.line_number}`)),
            currency,
          })),
        },
      });
      formEl.reset();
      setConvertingId(null);
      setConvertSupplierId("");
      setConvertItemByLine({});
      setMessage(p.requestConverted);
      if (converted.purchase_order_id) await attachAfterSave(converted.purchase_order_id, receiptFiles);
      await Promise.all([reloadRequests(), reloadOrdersAndCatalog()]);
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "STALE_VERSION") {
        setError(formatApiError(err));
        await reloadRequests();
        return;
      }
      setError(formatApiError(err));
    }
  }

  async function setPurchaseDate(poId: string, invoiceDate: string) {
    setError(null);
    try {
      await writeProcurementMutation.mutateAsync({
        path: `procurement/purchase-orders/${poId}`,
        method: "PATCH",
        body: { invoice_date: invoiceDate },
      });
      await refreshAffectedPo(poId);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function setDestinationSite(poId: string, destinationSiteId: string) {
    setError(null);
    try {
      await writeProcurementMutation.mutateAsync({
        path: `procurement/purchase-orders/${poId}`,
        method: "PATCH",
        body: { destination_site_id: destinationSiteId },
      });
      setMessage(p.orderSiteChanged);
      await refreshAffectedPo(poId);
    } catch (err) {
      setError(formatApiError(err));
      throw err;
    }
  }

  async function provisionPoCatalog(poId: string) {
    setError(null);
    setCatalogBusy(true);
    try {
      await writeProcurementMutation.mutateAsync({
        path: `procurement/purchase-orders/${poId}/catalog-lines`,
        method: "POST",
        body: {},
      });
      setMessage(p.provisionCatalogDone);
      await refreshAffectedPo(poId);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setCatalogBusy(false);
    }
  }

  async function confirmPo(poId: string) {
    setError(null);
    setApproving(true);
    const po = orders.find((row) => row.id === poId);
    try {
      if (po && po.status === "DRAFT" && isShaPoNumber(po.po_number)) {
        await writeProcurementMutation.mutateAsync({
          path: `procurement/purchase-orders/${poId}/catalog-lines`,
          method: "POST",
          body: {},
        });
      }
      await writeProcurementMutation.mutateAsync({
        path: `procurement/purchase-orders/${poId}/confirm`,
        method: "POST",
        body: {},
      });
      setMessage(p.poConfirmed);
      closeOrderDetail();
      if (po && isShaPoNumber(po.po_number)) {
        await reloadOrdersAndCatalog();
      } else {
        await refreshAffectedPo(poId);
      }
      await reloadRequests().catch(() => undefined);
    } catch (err) {
      setError(formatApiError(err));
      await reloadOrdersAndCatalog().catch(() => undefined);
    } finally {
      setApproving(false);
    }
  }

  async function cancelPo(poId: string) {
    setError(null);
    try {
      await writeProcurementMutation.mutateAsync({
        path: `procurement/purchase-orders/${poId}/cancel`,
        method: "POST",
        body: {},
      });
      setMessage(p.poCancelled);
      closeOrderDetail();
      await refreshAffectedPo(poId);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function cancelLine(poId: string, lineId: string) {
    setError(null);
    try {
      await writeProcurementMutation.mutateAsync({
        path: `procurement/purchase-orders/${poId}/lines/${lineId}/cancel`,
        method: "POST",
        body: {},
      });
      setMessage(p.poLineCancelled);
      await refreshAffectedPo(poId);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function receiveLine(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!selectedBinId) {
      setError({
        title: c.binRequiredTitle,
        guidance: p.binRequiredGuidanceReceive,
      });
      return;
    }
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    const lineId = String(form.get("purchase_order_line_id"));
    const selected = receivableLines.find((entry) => entry.line.line_id === lineId);
    const item = selected ? itemById[selected.line.item_id] : undefined;
    try {
      const received = await receiveLineMutation.mutateAsync({
        purchase_order_line_id: lineId,
        bin_id: selectedBinId,
        quantity: String(form.get("quantity")),
        qty_uom: String(form.get("qty_uom") || selected?.line.qty_uom || ""),
        unit_cost: String(form.get("unit_cost") || selected?.line.unit_cost || ""),
        currency: String(form.get("currency") || selected?.line.currency || "USD"),
        lot_code: String(form.get("lot_code")),
        expiry_date: String(form.get("expiry_date") || "") || null,
      });
      const txnMsg = p.lineReceivedTxn.replace("{txnId}", received.input_transaction_id);
      if (item?.item_class === "medical_product" && !form.get("expiry_date")) {
        setMessage(`${p.receivedMedicalExpiry} ${txnMsg}`);
      } else {
        setMessage(txnMsg);
      }
      formEl.reset();
      setReceiveLineId("");
      setReceiveMode("browse");
      if (selected) {
        await refreshAffectedPo(selected.po.id);
      } else {
        await reload();
      }
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  const tabClass = (active: boolean) =>
    `min-h-11 px-3 py-2 text-sm border-b-2 -mb-px transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal ${
      active
        ? "border-teal text-teal-deep font-semibold"
        : "border-transparent text-ink-muted hover:text-ink hover:bg-teal-soft/50"
    }`;

  return (
    <div className="space-y-8 w-full min-w-0">
      <header>
        <ModuleTitle title={p.title} helpSlug="procurement" helpAnchor={tab} />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{p.subtitle}</p>
      </header>

      {!requestsEnabled && !ordersEnabled && !receiveEnabled ? (
        <ModuleDisabledNotice guidance={t.admin.procurementModuleDisabled} />
      ) : (
      <>

      <div className="flex gap-1 border-b border-line" role="tablist" aria-label={p.title}>
        {canRequestsTab ? (
        <button
          type="button"
          role="tab"
          aria-selected={tab === "requests"}
          className={tabClass(tab === "requests")}
          onClick={() => setTab("requests")}
        >
          {p.tabRequests}
        </button>
        ) : null}
        {canOrders ? (
        <button
          type="button"
          role="tab"
          aria-selected={tab === "orders"}
          className={tabClass(tab === "orders")}
          onClick={() => setTab("orders")}
        >
          {p.tabOrders}
        </button>
        ) : null}
        {canReceive ? (
        <button
          type="button"
          role="tab"
          aria-selected={tab === "receive"}
          className={tabClass(tab === "receive")}
          onClick={() => setTab("receive")}
        >
          {p.tabReceive}
        </button>
        ) : null}
      </div>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      {tab === "requests" && canRequestsTab ? (
        <div className="space-y-8" role="tabpanel">
          <p className="text-sm text-ink-muted leading-relaxed max-w-2xl">{p.requestsIntro}</p>

          <div className="flex gap-1 border-b border-line" role="tablist" aria-label={p.tabRequests}>
            {canRaiseRequests ? (
              <button
                type="button"
                role="tab"
                aria-selected={requestsMode === "create"}
                className={tabClass(requestsMode === "create")}
                onClick={() => setRequestsMode("create")}
              >
                {p.ordersTabCreate}
              </button>
            ) : null}
            <button
              type="button"
              role="tab"
              aria-selected={requestsMode === "browse" || !canRaiseRequests}
              className={tabClass(requestsMode === "browse" || !canRaiseRequests)}
              onClick={() => setRequestsMode("browse")}
            >
              {p.ordersTabBrowse}
            </button>
          </div>

          {canRaiseRequests && requestsMode === "create" ? (
          <form onSubmit={createRequest} className="grid sm:grid-cols-2 gap-4 vp-panel">
            <p className="sm:col-span-2 font-medium">{p.createRequest}</p>
            <FormField label={p.destinationSiteRequest} description={p.destinationSiteHelp}>
              <p className="border border-line bg-block-soft/40 px-2.5 py-2 text-sm text-ink">
                {destinationSite ? locationLabel(destinationSite) : p.destinationSiteFromSpine}
              </p>
            </FormField>
            <FormField label={p.productOption} description={p.productHelp}>
              <Select
                name="reference_product_id"
                required
                value={requestProductId}
                onChange={(e) => setRequestProductId(e.target.value)}
                className="w-full border border-line px-2.5 py-2"
              >
                <option value="">{p.productOption}</option>
                {activeProducts.map((product) => (
                  <option key={product.id} value={product.id}>
                    {productOptionLabel(product)}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField label={p.qtyRequestedPlaceholder} description={p.qtyRequestedHelp}>
              <input
                name="qty_requested"
                required
                placeholder={p.qtyRequestedPlaceholder}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={p.uomFromProduct} description={p.uomFromProductHelp}>
              <p className="border border-line bg-block-soft/40 px-2.5 py-2 text-sm text-ink code">
                {requestProduct?.base_uom || "—"}
              </p>
            </FormField>
            <FormField label={p.noteOptional} description={p.noteHelp} className="sm:col-span-2">
              <input
                name="note"
                placeholder={p.noteOptional}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <button
              type="submit"
              disabled={!destinationSite || !requestProduct}
              className="sm:col-span-2 vp-btn-primary py-2 disabled:opacity-40"
            >
              {p.createRequestButton}
            </button>
          </form>
          ) : (
          <div className="vp-list">
            <div className="px-4 py-3 border-b border-line flex flex-wrap gap-3 items-center justify-between">
              <p className="font-medium">{p.requestInbox}</p>
              <FormField label={p.filterStatus} description={p.filterStatus} className="min-w-[12rem]">
                <Select keepOrder
                  value={requestFilter}
                  onChange={(e) => setRequestFilter(e.target.value as RequestFilter)}
                  className="w-full border border-line px-2.5 py-1.5 text-sm"
                  aria-label={p.filterStatus}
                >
                  <option value="draft">{p.filterDraft}</option>
                  <option value="approved">{p.filterApproved}</option>
                  <option value="closed">{p.filterClosed}</option>
                </Select>
              </FormField>
            </div>
            <ul className="divide-y divide-line">
              {requests.length === 0 ? (
                <li className="px-4 py-6 space-y-3">
                  <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
                    {p.noRequestsYet}
                  </p>
                  {canRaiseRequests ? (
                    <button
                      type="button"
                      className="vp-btn-primary px-4 py-2 text-sm"
                      onClick={() => setRequestsMode("create")}
                    >
                      {p.emptyRequestsCta}
                    </button>
                  ) : null}
                </li>
              ) : null}
              {requests.map((req) => (
                <li key={req.id} className="px-4 py-3 text-sm space-y-2">
                  <div className="flex flex-wrap gap-3 items-center justify-between">
                    <div>
                      <p className="font-medium code">{req.id.slice(0, 8)}…</p>
                      <p className="text-ink-muted">
                        {p.requestStatus[req.status] ?? req.status} · v{req.version} ·{" "}
                        {p.linesCount.replace("{count}", String(req.lines.length))}
                        {req.note ? ` · ${req.note}` : ""}
                      </p>
                      <AuditStamp
                        author={req.author_display_name || req.author_email}
                        createdAt={req.created_at}
                      />
                    </div>
                    <div className="flex flex-wrap gap-3 items-center">
                      {req.status === "draft" && canApprove ? (
                        <>
                          <button
                            type="button"
                            className="underline text-teal"
                            onClick={() => void decideRequest(req.id, req.version, "approve")}
                          >
                            {p.approve}
                          </button>
                          <button
                            type="button"
                            className="underline text-block"
                            onClick={() => void decideRequest(req.id, req.version, "reject")}
                          >
                            {p.reject}
                          </button>
                        </>
                      ) : null}
                      {(req.status === "draft" || req.status === "approved") && canRaiseRequests ? (
                        <button
                          type="button"
                          className="underline text-block"
                          onClick={() => void cancelRequest(req.id, req.version)}
                        >
                          {c.cancel}
                        </button>
                      ) : null}
                      {req.status === "approved" && canConvert ? (
                        <button
                          type="button"
                          className="underline text-teal"
                          onClick={() => openConvert(req)}
                        >
                          {p.convertToPo}
                        </button>
                      ) : null}
                    </div>
                  </div>
                  <ul className="ml-2 space-y-1 border-l border-line pl-3">
                    {req.lines.map((line) => {
                      const product = productById[line.reference_product_id];
                      return (
                        <li key={line.line_id} className="code text-xs">
                          L{line.line_number} ·{" "}
                          {product
                            ? productOptionLabel(product)
                            : line.reference_product_id.slice(0, 8)}{" "}
                          · {line.qty_requested} {line.qty_uom}
                        </li>
                      );
                    })}
                  </ul>
                  {convertingId === req.id ? (
                    <form
                      onSubmit={(e) => void convertRequest(e, req)}
                      className="grid sm:grid-cols-2 gap-3 mt-2 vp-panel"
                    >
                      <p className="sm:col-span-2 font-medium">{p.convertTitle}</p>
                      <FormField label={p.supplierOption} description={p.supplierHelp}>
                        <Select
                          name="supplier_id"
                          required
                          value={convertSupplierId}
                          onChange={(e) => onConvertSupplierChange(req, e.target.value)}
                          className="w-full border border-line px-2.5 py-2"
                        >
                          <option value="">{p.supplierOption}</option>
                          {suppliers.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.code} — {s.name}
                            </option>
                          ))}
                        </Select>
                      </FormField>
                      <FormField label={p.poNumberPlaceholder} description={p.poNumberHelp}>
                        <input
                          name="po_number"
                          placeholder={p.poNumberPlaceholder}
                          className="w-full border border-line px-2.5 py-2"
                        />
                      </FormField>
                      <FormField label={p.supplierInvoiceRef} description={p.supplierInvoiceRefHelp}>
                        <input
                          name="supplier_invoice_ref"
                          placeholder={p.supplierInvoiceRefPlaceholder}
                          className="w-full border border-line px-2.5 py-2"
                        />
                      </FormField>
                      <FormField label={p.receipts} description={p.receiptsHelp}>
                        <input
                          type="file"
                          name="receipts"
                          multiple
                          accept={RECEIPT_ACCEPT}
                          className={RECEIPT_INPUT_CLASS}
                        />
                      </FormField>
                      <FormField label={p.currency} description={c.currencyHelp}>
                        <CurrencySelect required />
                      </FormField>
                      {req.lines.map((line) => {
                        const product = productById[line.reference_product_id];
                        const suggestions = convertSupplierId
                          ? itemsForRequestedProduct(
                              items,
                              line.reference_product_id,
                              convertSupplierId,
                            )
                          : [];
                        return (
                          <div key={line.line_id} className="sm:col-span-2 grid sm:grid-cols-2 gap-3">
                            <FormField
                              label={`${p.convertItemLabel} · L${line.line_number}`}
                              description={
                                product
                                  ? `${p.convertItemHelp} · ${productOptionLabel(product)}`
                                  : p.convertItemHelp
                              }
                            >
                              <Select
                                required
                                disabled={!convertSupplierId}
                                value={convertItemByLine[line.line_number] ?? ""}
                                onChange={(e) =>
                                  setConvertItemByLine((cur) => ({
                                    ...cur,
                                    [line.line_number]: e.target.value,
                                  }))
                                }
                                className="w-full border border-line px-2.5 py-2 disabled:opacity-40"
                              >
                                <option value="">
                                  {convertSupplierId ? p.convertItemOption : p.convertPickSupplierFirst}
                                </option>
                                {suggestions.map((item) => (
                                  <option key={item.id} value={item.id}>
                                    {itemOptionLabel(item)}
                                    {item.supplier_id === convertSupplierId ? ` · ${p.suggestedItem}` : ""}
                                  </option>
                                ))}
                              </Select>
                            </FormField>
                            <FormField
                              label={`${p.unitCostPlaceholder} · L${line.line_number}`}
                              description={p.unitCostHelp}
                            >
                              <input
                                name={`unit_cost_${line.line_number}`}
                                required
                                placeholder={p.unitCostPlaceholder}
                                className="w-full border border-line px-2.5 py-2"
                              />
                            </FormField>
                          </div>
                        );
                      })}
                      <button
                        type="submit"
                        className="sm:col-span-2 vp-btn-primary py-2"
                      >
                        {p.convertButton}
                      </button>
                    </form>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
          )}
        </div>
      ) : null}

      {tab === "orders" && canOrders ? (
        <div className="space-y-8" role="tabpanel">
          <p className="text-sm text-ink-muted leading-relaxed max-w-2xl">{p.ordersIntro}</p>

          <div className="flex gap-1 border-b border-line" role="tablist" aria-label={p.tabOrders}>
            <button
              type="button"
              role="tab"
              aria-selected={ordersMode === "create"}
              className={tabClass(ordersMode === "create")}
              onClick={() => setOrdersMode("create")}
            >
              {p.ordersTabCreate}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={ordersMode === "browse"}
              className={tabClass(ordersMode === "browse")}
              onClick={() => setOrdersMode("browse")}
            >
              {p.ordersTabBrowse}
            </button>
          </div>

          {ordersMode === "create" ? (
          <form onSubmit={createPo} className="grid sm:grid-cols-2 gap-4 vp-panel">
            <p className="sm:col-span-2 font-medium">{p.createPo}</p>
            <FormField label={p.supplierOption} description={p.supplierHelp}>
              <Select name="supplier_id" required className="w-full border border-line px-2.5 py-2">
                <option value="">{p.supplierOption}</option>
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} — {s.name}
                  </option>
                ))}
              </Select>
              {suppliers.length === 0 ? (
                <p className="text-xs text-ink-muted mt-1.5">
                  {p.noSuppliersHint}{" "}
                  <Link href="/suppliers" className="underline text-teal">
                    {p.registerSuppliersInCatalog}
                  </Link>
                </p>
              ) : null}
            </FormField>
            <FormField label={p.destinationSite} description={p.destinationSiteHelp}>
              <p className="border border-line bg-block-soft/40 px-2.5 py-2 text-sm text-ink">
                {destinationSite ? locationLabel(destinationSite) : p.destinationSiteFromSpine}
              </p>
            </FormField>
            <FormField label={p.poNumberPlaceholder} description={p.poNumberHelp}>
              <input
                name="po_number"
                placeholder={p.poNumberPlaceholder}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={p.supplierInvoiceRef} description={p.supplierInvoiceRefHelp}>
              <input
                name="supplier_invoice_ref"
                placeholder={p.supplierInvoiceRefPlaceholder}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={p.receipts} description={p.receiptsHelp}>
              <input type="file" name="receipts" multiple accept={RECEIPT_ACCEPT} className={RECEIPT_INPUT_CLASS} />
            </FormField>
            <section className="sm:col-span-2 space-y-3" aria-labelledby="po-create-lines-heading">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 id="po-create-lines-heading" className="text-sm font-semibold text-ink">
                  {p.poLinesHeading}
                </h3>
                <button
                  type="button"
                  className="vp-btn-secondary min-h-9 px-3 py-1.5 text-sm"
                  onClick={() => {
                    nextPoLineSeq.current += 1;
                    setPoLines((prev) => [
                      ...prev,
                      createEmptyPoLine(String(nextPoLineSeq.current)),
                    ]);
                  }}
                >
                  {p.addPoLine}
                </button>
              </div>
              <ul className="space-y-3 list-none p-0 m-0">
                {poLines.map((line, index) => (
                  <li key={line.key} className="vp-tile space-y-3 p-3.5">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-medium uppercase tracking-[0.04em] text-ink-muted">
                        {p.poLineLabel.replace("{n}", String(index + 1))}
                      </p>
                      {poLines.length > 1 ? (
                        <button
                          type="button"
                          className="text-xs text-block underline underline-offset-2"
                          onClick={() =>
                            setPoLines((prev) => prev.filter((row) => row.key !== line.key))
                          }
                        >
                          {p.removePoLine}
                        </button>
                      ) : null}
                    </div>
                    <div className="grid sm:grid-cols-2 gap-3">
                      <div className="sm:col-span-2">
                        <FormField label={c.item} description={c.itemHelp}>
                          <Select
                            name={`po_line_item_${index}`}
                            required
                            value={line.item_id}
                            onChange={(event) =>
                              updatePoLine(line.key, { item_id: event.target.value })
                            }
                            className="w-full border border-line px-2.5 py-2"
                          >
                            <option value="">{c.item}</option>
                            {items.map((i) => (
                              <option key={i.id} value={i.id}>
                                {itemOptionLabel(i)}
                              </option>
                            ))}
                          </Select>
                        </FormField>
                      </div>
                      <FormField label={p.qtyOrderedPlaceholder} description={p.qtyOrderedHelp}>
                        <input
                          name={`po_line_qty_${index}`}
                          inputMode="decimal"
                          required
                          value={line.qty_ordered}
                          onChange={(event) =>
                            updatePoLine(line.key, { qty_ordered: event.target.value })
                          }
                          placeholder={p.qtyOrderedPlaceholder}
                          className="w-full border border-line px-2.5 py-2"
                        />
                      </FormField>
                      <FormField label={c.uom} description={c.uomHelp}>
                        <input
                          name={`po_line_uom_${index}`}
                          required
                          value={line.qty_uom}
                          onChange={(event) =>
                            updatePoLine(line.key, { qty_uom: event.target.value })
                          }
                          placeholder={c.uom}
                          className="w-full border border-line px-2.5 py-2"
                        />
                      </FormField>
                      <FormField label={p.unitCostPlaceholder} description={p.unitCostHelp}>
                        <input
                          name={`po_line_cost_${index}`}
                          inputMode="decimal"
                          required
                          value={line.unit_cost}
                          onChange={(event) =>
                            updatePoLine(line.key, { unit_cost: event.target.value })
                          }
                          placeholder={p.unitCostPlaceholder}
                          className="w-full border border-line px-2.5 py-2"
                        />
                      </FormField>
                      <FormField label={p.currency} description={c.currencyHelp}>
                        <CurrencySelect
                          name={`po_line_currency_${index}`}
                          value={line.currency}
                          onChange={(currency) => updatePoLine(line.key, { currency })}
                          ariaLabel={p.currency}
                          required
                        />
                      </FormField>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
            <button
              type="submit"
              disabled={!destinationSite}
              className="sm:col-span-2 vp-btn-primary py-2 disabled:opacity-40"
            >
              {p.createPoButton}
            </button>
          </form>
          ) : (
          <PrefsTablePanel
            title={p.purchaseOrders}
            prefs={orderPrefs}
            prefsLabels={t.tablePrefs}
            showPrefs={orders.length > 0}
            refresh={{
              label: t.common.refresh,
              busyLabel: t.common.refreshing,
              busy: listRefreshing,
              onClick: () =>
                void reloadOrdersAndCatalog().catch((err) => setError(formatApiError(err))),
            }}
          >
            <PrefsTable
              prefs={orderPrefs}
              rows={orderPaging.pageRows}
              getRowKey={(po) => po.id}
              getRowClassName={(po) => {
                const rowTone = poStatusTones[po.status as PoHeaderStatus] ?? "neutral";
                return statusTableRowClass(rowTone, statusHighlightMode);
              }}
              empty={
                <div className="space-y-3">
                  <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
                    {p.noOrdersYet}
                  </p>
                  <button
                    type="button"
                    className="vp-btn-primary px-4 py-2 text-sm"
                    onClick={() => setOrdersMode("create")}
                  >
                    {p.emptyOrdersCta}
                  </button>
                </div>
              }
              cellClassName={(col, po) => {
                if (col.id === "invoice") return "text-ink-muted";
                if (col.id === "date") {
                  return `whitespace-nowrap tabular-nums ${po.invoice_date ? "text-ink" : "text-ink-muted"}`;
                }
                if (col.id === "actions") return "whitespace-nowrap";
                if (col.id !== "number") return "text-ink";
                return undefined;
              }}
              renderCell={(col, po) => {
                if (col.id === "number") {
                  return (
                    <>
                      <p className="font-medium code break-all text-ink">{po.po_number}</p>
                      <AuditStamp
                        author={po.author_display_name || po.author_email}
                        createdAt={po.created_at}
                      />
                    </>
                  );
                }
                if (col.id === "receipt") return po.receipt_filename || "—";
                if (col.id === "status") {
                  return (
                    <PoStatusBadge
                      status={po.status}
                      label={p.poStatus[po.status] ?? po.status}
                      poStatusTones={poStatusTones}
                      highlightMode={statusHighlightMode}
                    />
                  );
                }
                if (col.id === "invoice") return po.supplier_invoice_ref || "—";
                if (col.id === "date") return formatDate(po.invoice_date, locale);
                if (col.id === "lines") {
                  const count = po.linesLoaded
                    ? po.lines.length
                    : typeof po.line_count === "number"
                      ? po.line_count
                      : null;
                  return count === null
                    ? "—"
                    : p.linesCount.replace("{count}", String(count));
                }
                if (col.id === "tags") {
                  const tags = tagsForOrder(po, itemById);
                  if (tags.length === 0) return <span className="text-ink-muted">—</span>;
                  return (
                    <div className="flex flex-wrap gap-1">
                      {tags.map((tag) => (
                        <span
                          key={tag}
                          className="rounded-sm border border-line bg-surface-raised/70 px-1.5 py-0.5 text-[11px] text-ink-muted"
                        >
                          {tag}
                        </span>
                      ))}
                    </div>
                  );
                }
                if (col.id === "actions") {
                  const ledgerEnabled = canOpenLedgerCorrection(po);
                  const actionClass =
                    "inline-flex h-9 w-9 items-center justify-center rounded-sm border border-line/80 bg-surface-raised/70 text-ink transition-[background-color,border-color] duration-150 hover:bg-teal-soft/70 hover:border-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:pointer-events-none disabled:opacity-40";
                  return (
                    <div className="flex flex-nowrap items-center justify-end gap-2">
                      <button
                        type="button"
                        aria-label={p.orderDetail}
                        title={p.orderDetail}
                        className={actionClass}
                        onClick={() => {
                          setError(null);
                          setOpenOrderId(po.id);
                        }}
                      >
                        <OrderDetailIcon className="h-4 w-4" />
                      </button>
                      {canReceive && po.confirmed_at && !po.cancelled_at ? (
                        <button
                          type="button"
                          aria-label={p.goToReceive}
                          title={p.goToReceive}
                          className={actionClass}
                          onClick={() => setReceiveMode("create")}
                        >
                          <ReceiveArrivalIcon className="h-4 w-4" />
                        </button>
                      ) : null}
                      {ledgerEnabled ? (
                        <Link
                          href={ledgerCorrectionHref(po)}
                          aria-label={p.goToLedgerCorrection}
                          title={p.goToLedgerCorrection}
                          className={actionClass}
                        >
                          <LedgerCorrectionIcon className="h-4 w-4" />
                        </Link>
                      ) : (
                        <button
                          type="button"
                          aria-label={p.goToLedgerCorrectionDisabled}
                          title={p.goToLedgerCorrectionDisabled}
                          className={actionClass}
                          disabled
                        >
                          <LedgerCorrectionIcon className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  );
                }
                return null;
              }}
              pagination={{
                labels: t.tablePagination,
                pageIndex: orderPaging.pageIndex,
                pageCount: orderPaging.pageCount,
                total: orderPaging.total,
                pageSize: orderPaging.pageSize,
                onPageChange: orderPaging.setPageIndex,
              }}
            />
          </PrefsTablePanel>
          )}
        </div>
      ) : null}

      <DetailDialog
        open={openOrderId !== null}
        title={p.orderDetailTitle}
        onClose={closeOrderDetail}
        closeLabel={c.close}
        wide
      >
        {openOrder?.linesLoaded ? (
          <OrderDetail
            po={openOrder}
            supplierName={
              supplierById[openOrder.supplier_id]
                ? `${supplierById[openOrder.supplier_id].code} — ${supplierById[openOrder.supplier_id].name}`
                : null
            }
            siteName={openOrderSite ? locationLabel(openOrderSite) : null}
            sites={sites}
            itemById={itemById}
            onPurchaseDate={(value) => void setPurchaseDate(openOrder.id, value)}
            onDestinationSite={(siteId) => setDestinationSite(openOrder.id, siteId)}
            onApprove={() => void confirmPo(openOrder.id)}
            approving={approving}
            actionError={error}
            onCancelOrder={() => void cancelPo(openOrder.id)}
            onCancelLine={(lineId) => void cancelLine(openOrder.id, lineId)}
            onError={setError}
            receiptBacked={isShaPoNumber(openOrder.po_number)}
            onProvisionCatalog={
              catalogBusy ? undefined : () => void provisionPoCatalog(openOrder.id)
            }
            ledgerEnabled={settings.ledger_module_enabled}
            poStatusTones={poStatusTones}
            statusHighlightMode={statusHighlightMode}
          />
        ) : (
          <p className="text-sm text-ink-muted">{c.loading}</p>
        )}
      </DetailDialog>

      {tab === "receive" && canReceive ? (
        <div className="space-y-8" role="tabpanel">
          <p className="text-sm text-ink-muted leading-relaxed max-w-2xl">{p.receiveIntro}</p>

          <div className="flex gap-1 border-b border-line" role="tablist" aria-label={p.tabReceive}>
            <button
              type="button"
              role="tab"
              aria-selected={receiveMode === "create"}
              className={tabClass(receiveMode === "create")}
              onClick={() => setReceiveMode("create")}
            >
              {p.ordersTabCreate}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={receiveMode === "browse"}
              className={tabClass(receiveMode === "browse")}
              onClick={() => setReceiveMode("browse")}
            >
              {p.ordersTabBrowse}
            </button>
          </div>

          {receiveMode === "create" ? (
          <>
          <div className="vp-panel space-y-1">
            <p className="text-xs tracking-wide text-ink-muted uppercase">{p.arrivalLocation}</p>
            <p className="text-sm text-ink">
              {destinationSite && selectedBinId
                ? `${locationLabel(destinationSite)} · ${selectedBinId.slice(0, 8)}…`
                : p.destinationSiteFromSpine}
            </p>
          </div>

          <form onSubmit={receiveLine} className="grid sm:grid-cols-2 gap-4 vp-panel">
            <p className="sm:col-span-2 font-medium">{p.receiveTitle}</p>
            <FormField
              label={p.confirmedPoLine}
              description={p.confirmedPoLineHelp}
              className="sm:col-span-2"
            >
              <Select
                name="purchase_order_line_id"
                required
                value={receiveLineId}
                onChange={(e) => setReceiveLineId(e.target.value)}
                disabled={receiveHydrating || receivableLines.length === 0}
                className="w-full border border-line px-2.5 py-2 disabled:opacity-40"
              >
                <option value="">
                  {receiveHydrating
                    ? p.loadingReceivableLines
                    : receivableLines.length === 0
                      ? p.noReceivableLines
                      : p.confirmedPoLine}
                </option>
                {receivableLines.map(({ line, label }) => (
                  <option key={line.line_id} value={line.line_id}>
                    {label}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField label={c.quantity} description={c.quantityHelp}>
              <input
                name="quantity"
                required
                placeholder={c.quantity}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={c.uom} description={c.uomHelp}>
              <input
                name="qty_uom"
                placeholder={p.qtyUomDefaultLine}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={p.unitCostDefaultLine} description={p.unitCostHelp}>
              <input
                name="unit_cost"
                placeholder={p.unitCostDefaultLine}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={p.currency} description={c.currencyHelp}>
              <CurrencySelect />
            </FormField>
            <FormField label={c.lotCodeOptional} description={c.lotCodeHelp}>
              <input
                name="lot_code"
                placeholder={c.lotCodeOptional}
                className="w-full border border-line px-2 py-2 code"
              />
            </FormField>
            <FormField label={p.expiryDate} description={p.expiryDateHelp}>
              <input name="expiry_date" type="date" className="w-full border border-line px-2.5 py-2" />
            </FormField>
            <button
              type="submit"
              disabled={!selectedBinId || receivableLines.length === 0}
              className="sm:col-span-2 vp-btn-primary py-2 disabled:opacity-40"
            >
              {p.receiveLot}
            </button>
          </form>
          </>
          ) : (
          <div className="vp-list">
            <div className="px-4 py-3 border-b border-line">
              <p className="font-medium">{p.receivableLinesTitle}</p>
            </div>
            <ul className="divide-y divide-line">
              {receiveHydrating ? (
                <li className="px-4 py-6 text-sm text-ink-muted">{p.loadingReceivableLines}</li>
              ) : receivableLines.length === 0 ? (
                <li className="px-4 py-6 space-y-3">
                  <p className="text-sm text-ink-muted text-pretty leading-relaxed max-w-prose">
                    {p.noReceivableLines}
                  </p>
                  {canOrders ? (
                    <button
                      type="button"
                      className="vp-btn-primary px-4 py-2 text-sm"
                      onClick={() => setTab("orders")}
                    >
                      {p.emptyReceiveCta}
                    </button>
                  ) : null}
                </li>
              ) : (
                receivableLines.map(({ po, line, label }) => (
                  <li
                    key={line.line_id}
                    className="px-4 py-3 text-sm flex flex-wrap gap-3 items-center justify-between"
                  >
                    <div>
                      <p className="font-medium code break-all">{label}</p>
                      <p className="text-ink-muted">
                        {p.poStatus[po.status as PoHeaderStatus] ?? po.status}
                      </p>
                    </div>
                    <button
                      type="button"
                      className="underline text-teal"
                      onClick={() => {
                        setReceiveLineId(line.line_id);
                        setReceiveMode("create");
                      }}
                    >
                      {p.receiveLot}
                    </button>
                  </li>
                ))
              )}
            </ul>
          </div>
          )}
        </div>
      ) : null}
      </>
      )}
    </div>
  );
}
