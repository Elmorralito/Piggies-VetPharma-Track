"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { AuditStamp } from "@/components/AuditStamp";
import { CurrencySelect } from "@/components/CurrencySelect";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { ApiClientError } from "@/lib/errors";
import { hasPermission } from "@/lib/acl";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { itemOptionLabel } from "@/lib/itemLabel";
import { locationLabel } from "@/lib/locationLabel";
import type { InventoryItem, SiteNode } from "@/lib/types";

import { PoReceipts } from "./PoReceipts";
import { oversizedReceipt, RECEIPT_ACCEPT, uploadReceipts } from "./receipts";

const RECEIPT_INPUT_CLASS =
  "w-full border border-line px-2.5 py-1.5 text-sm file:mr-3 file:border-0 file:bg-teal-soft file:px-2.5 file:py-1 file:text-teal-deep";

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
};

type PurchaseOrderSummary = {
  id: string;
  po_number: string;
  status: string;
  supplier_id: string;
  destination_site_id: string;
  supplier_invoice_ref?: string | null;
  cancelled_at?: string | null;
  created_at?: string | null;
  author_display_name?: string | null;
  author_email?: string | null;
};

type PurchaseOrderDetail = PurchaseOrderSummary & {
  confirmed_at: string | null;
  lines: PurchaseOrderLine[];
};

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
type RequestFilter = "draft" | "approved" | "closed";

function resolveTab(raw: string | null): Tab {
  if (raw === "receive") return "receive";
  if (raw === "requests") return "requests";
  return "orders";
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

export default function ProcurementClient() {
  const t = useMessages();
  const c = t.common;
  const p = t.procurement;
  const router = useRouter();
  const searchParams = useSearchParams();
  const tab = resolveTab(searchParams.get("tab"));
  const requestFilter = resolveRequestFilter(searchParams.get("pr_status"));
  const { selectedBinId, sites, auth } = useSelectedBin();
  const destinationSite = useMemo(
    () => siteForBin(sites, selectedBinId),
    [sites, selectedBinId],
  );
  const siteId = destinationSite?.id ?? null;
  const canRaiseRequests = hasPermission(auth, "procurement.requests", siteId);
  const canApprove = hasPermission(auth, "procurement.approve", siteId);
  const canOrders = hasPermission(auth, "procurement.orders", siteId);
  const canReceive = hasPermission(auth, "procurement.receive", siteId);
  const canConvert = canOrders;
  const canRequestsTab = canRaiseRequests || canApprove || canOrders;

  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [orders, setOrders] = useState<PurchaseOrderDetail[]>([]);
  const [requests, setRequests] = useState<PurchaseRequest[]>([]);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [products, setProducts] = useState<ReferenceProduct[]>([]);
  const [requestProductId, setRequestProductId] = useState("");
  const [convertingId, setConvertingId] = useState<string | null>(null);
  const [convertSupplierId, setConvertSupplierId] = useState("");
  const [convertItemByLine, setConvertItemByLine] = useState<Record<number, string>>({});
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const itemById = useMemo(() => {
    const map: Record<string, InventoryItem> = {};
    for (const item of items) map[item.id] = item;
    return map;
  }, [items]);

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
    const qs = params.toString();
    router.replace(qs ? `/procurement?${qs}` : "/procurement");
    setError(null);
    setMessage(null);
    setConvertingId(null);
  }

  function setRequestFilter(next: RequestFilter) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("tab", "requests");
    if (next === "draft") params.delete("pr_status");
    else params.set("pr_status", next);
    router.replace(`/procurement?${params.toString()}`);
    setError(null);
    setMessage(null);
    setConvertingId(null);
  }

  async function reloadOrdersAndCatalog() {
    const [s, poList, i, prod] = await Promise.all([
      apiFetch<{ items: Supplier[] }>("procurement/suppliers", { searchParams: { limit: "100" } }),
      apiFetch<{ items: PurchaseOrderSummary[] }>("procurement/purchase-orders", {
        searchParams: { limit: "50" },
      }),
      apiFetch<{ items: InventoryItem[] }>("items", { searchParams: { limit: "200" } }),
      apiFetch<{ items: ReferenceProduct[] }>("products", { searchParams: { limit: "200" } }),
    ]);
    const summaries = poList.items ?? [];
    const details = await Promise.all(
      summaries.map((po) => apiFetch<PurchaseOrderDetail>(`procurement/purchase-orders/${po.id}`)),
    );
    setSuppliers(s.items ?? []);
    setOrders(details);
    setItems(i.items ?? []);
    setProducts(prod.items ?? []);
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

  async function reloadRequests(filter: RequestFilter = requestFilter) {
    if (filter === "closed") {
      const batches = await Promise.all(
        ["rejected", "cancelled", "converted"].map((status) =>
          apiFetch<{ items: PurchaseRequest[] }>("purchase-requests", {
            searchParams: { status, limit: "50" },
          }),
        ),
      );
      const merged = batches.flatMap((body) => body.items ?? []);
      merged.sort((a, b) => a.id.localeCompare(b.id));
      setRequests(merged);
      return;
    }
    const body = await apiFetch<{ items: PurchaseRequest[] }>("purchase-requests", {
      searchParams: { status: filter, limit: "50" },
    });
    setRequests(body.items ?? []);
  }

  async function reload() {
    try {
      await Promise.all([reloadOrdersAndCatalog(), reloadRequests()]);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  useEffect(() => {
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- initial load only
  }, []);

  useEffect(() => {
    if (tab !== "requests") return;
    void reloadRequests(requestFilter).catch((err) => setError(formatApiError(err)));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- filter-driven reload
  }, [requestFilter, tab]);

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
      setError({ title: formatApiError(err).title, guidance: p.receiptUploadFailedAfterCreate });
    }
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
      const created = await apiFetch<{ id: string }>("procurement/purchase-orders", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          supplier_id: String(form.get("supplier_id")),
          destination_site_id: destinationSite.id,
          po_number: String(form.get("po_number")),
          supplier_invoice_ref: String(form.get("supplier_invoice_ref") || "").trim() || null,
          lines: [
            {
              item_id: String(form.get("item_id")),
              line_number: 1,
              qty_ordered: String(form.get("qty_ordered")),
              qty_uom: String(form.get("qty_uom")),
              unit_cost: String(form.get("unit_cost")),
              currency: String(form.get("currency") || "USD"),
            },
          ],
        },
      });
      formEl.reset();
      setMessage(p.poCreated);
      await attachAfterSave(created.id, receiptFiles);
      await reload();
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
      await apiFetch("purchase-requests", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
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
      setRequestFilter("draft");
      await reloadRequests("draft");
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function decideRequest(id: string, version: number, action: "approve" | "reject") {
    setError(null);
    try {
      await apiFetch(`purchase-requests/${id}/${action}`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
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
      await apiFetch(`purchase-requests/${id}/cancel`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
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
      const converted = await apiFetch<{ purchase_order_id: string | null }>(`purchase-requests/${req.id}/convert`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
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

  async function confirmPo(poId: string) {
    setError(null);
    try {
      await apiFetch(`procurement/purchase-orders/${poId}/confirm`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      setMessage(p.poConfirmed);
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function cancelPo(poId: string) {
    setError(null);
    try {
      await apiFetch(`procurement/purchase-orders/${poId}/cancel`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      setMessage(p.poCancelled);
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function cancelLine(poId: string, lineId: string) {
    setError(null);
    try {
      await apiFetch(`procurement/purchase-orders/${poId}/lines/${lineId}/cancel`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      setMessage(p.poLineCancelled);
      await reload();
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
      const received = await apiFetch<{ input_transaction_id: string }>("procurement/receive-line", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          purchase_order_line_id: lineId,
          bin_id: selectedBinId,
          quantity: String(form.get("quantity")),
          qty_uom: String(form.get("qty_uom") || selected?.line.qty_uom || ""),
          unit_cost: String(form.get("unit_cost") || selected?.line.unit_cost || ""),
          currency: String(form.get("currency") || selected?.line.currency || "USD"),
          lot_code: String(form.get("lot_code")),
                    expiry_date: String(form.get("expiry_date") || "") || null,
        },
      });
      const txnMsg = p.lineReceivedTxn.replace("{txnId}", received.input_transaction_id);
      if (item?.item_class === "medical_product" && !form.get("expiry_date")) {
        setMessage(`${p.receivedMedicalExpiry} ${txnMsg}`);
      } else {
        setMessage(txnMsg);
      }
      formEl.reset();
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  const tabClass = (active: boolean) =>
    `px-4 py-2.5 text-sm transition-colors border-b-2 -mb-px ${
      active
        ? "border-teal text-ink font-medium"
        : "border-transparent text-ink-muted hover:text-ink hover:bg-teal-soft/50"
    }`;

  return (
    <div className="space-y-8 w-full min-w-0">
      <header>
        <ModuleTitle title={p.title} helpSlug="procurement" helpAnchor={tab} />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{p.subtitle}</p>
      </header>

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

          {canRaiseRequests ? (
          <form onSubmit={createRequest} className="grid sm:grid-cols-2 gap-4 vp-panel">
            <p className="sm:col-span-2 font-medium">{p.createRequest}</p>
            <FormField label={p.destinationSiteRequest} description={p.destinationSiteHelp}>
              <p className="border border-line bg-block-soft/40 px-2.5 py-2 text-sm text-ink">
                {destinationSite ? locationLabel(destinationSite) : p.destinationSiteFromSpine}
              </p>
            </FormField>
            <FormField label={p.productOption} description={p.productHelp}>
              <select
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
              </select>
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
              className="sm:col-span-2 bg-teal text-surface-raised py-2 disabled:opacity-40"
            >
              {p.createRequestButton}
            </button>
          </form>
          ) : null}

          <div className="vp-list">
            <div className="px-4 py-3 border-b border-line flex flex-wrap gap-3 items-center justify-between">
              <p className="font-medium">{p.requestInbox}</p>
              <FormField label={p.filterStatus} description={p.filterStatus} className="min-w-[12rem]">
                <select
                  value={requestFilter}
                  onChange={(e) => setRequestFilter(e.target.value as RequestFilter)}
                  className="w-full border border-line px-2.5 py-1.5 text-sm"
                  aria-label={p.filterStatus}
                >
                  <option value="draft">{p.filterDraft}</option>
                  <option value="approved">{p.filterApproved}</option>
                  <option value="closed">{p.filterClosed}</option>
                </select>
              </FormField>
            </div>
            <ul className="divide-y divide-line">
              {requests.length === 0 ? (
                <li className="px-4 py-6 text-sm text-ink-muted">{p.noRequestsYet}</li>
              ) : null}
              {requests.map((req) => (
                <li key={req.id} className="px-4 py-3 text-sm space-y-2">
                  <div className="flex flex-wrap gap-3 items-center justify-between">
                    <div>
                      <p className="font-medium code">{req.id.slice(0, 8)}…</p>
                      <p className="text-ink-muted">
                        {req.status} · v{req.version} ·{" "}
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
                        <select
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
                        </select>
                      </FormField>
                      <FormField label={p.poNumberPlaceholder} description={p.poNumberHelp}>
                        <input
                          name="po_number"
                          required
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
                              <select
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
                              </select>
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
                        className="sm:col-span-2 bg-teal text-surface-raised py-2"
                      >
                        {p.convertButton}
                      </button>
                    </form>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}

      {tab === "orders" && canOrders ? (
        <div className="space-y-8" role="tabpanel">
          <p className="text-sm text-ink-muted leading-relaxed max-w-2xl">{p.ordersIntro}</p>

          <form onSubmit={createPo} className="grid sm:grid-cols-2 gap-4 vp-panel">
            <p className="sm:col-span-2 font-medium">{p.createPo}</p>
            <FormField label={p.supplierOption} description={p.supplierHelp}>
              <select name="supplier_id" required className="w-full border border-line px-2.5 py-2">
                <option value="">{p.supplierOption}</option>
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} — {s.name}
                  </option>
                ))}
              </select>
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
                required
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
            <FormField label={c.item} description={c.itemHelp}>
              <select name="item_id" required className="w-full border border-line px-2.5 py-2">
                <option value="">{c.item}</option>
                {items.map((i) => (
                  <option key={i.id} value={i.id}>
                    {itemOptionLabel(i)}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label={p.qtyOrderedPlaceholder} description={p.qtyOrderedHelp}>
              <input
                name="qty_ordered"
                required
                placeholder={p.qtyOrderedPlaceholder}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={c.uom} description={c.uomHelp}>
              <input name="qty_uom" required placeholder={c.uom} className="w-full border border-line px-2.5 py-2" />
            </FormField>
            <FormField label={p.unitCostPlaceholder} description={p.unitCostHelp}>
              <input
                name="unit_cost"
                required
                placeholder={p.unitCostPlaceholder}
                className="w-full border border-line px-2.5 py-2"
              />
            </FormField>
            <FormField label={p.currency} description={c.currencyHelp}>
              <CurrencySelect required />
            </FormField>
            <button
              type="submit"
              disabled={!destinationSite}
              className="sm:col-span-2 bg-teal text-surface-raised py-2 disabled:opacity-40"
            >
              {p.createPoButton}
            </button>
          </form>

          <div className="vp-list">
            <p className="px-4 py-3 font-medium border-b border-line">{p.purchaseOrders}</p>
            <ul className="divide-y divide-line">
              {orders.length === 0 ? (
                <li className="px-4 py-6 text-sm text-ink-muted">{p.noOrdersYet}</li>
              ) : null}
              {orders.map((po) => (
                <li key={po.id} className="px-4 py-3 text-sm space-y-2">
                  <div className="flex flex-wrap gap-3 items-center justify-between">
                    <div>
                      <p className="font-medium code">{po.po_number}</p>
                      <p className="text-ink-muted">
                        {po.status} · {p.linesCount.replace("{count}", String(po.lines.length))}
                        {po.supplier_invoice_ref ? ` · ${po.supplier_invoice_ref}` : ""}
                      </p>
                      <AuditStamp
                        author={po.author_display_name || po.author_email}
                        createdAt={po.created_at}
                      />
                    </div>
                    <div className="flex gap-3 items-center">
                      {po.status === "DRAFT" ? (
                        <button
                          type="button"
                          onClick={() => void confirmPo(po.id)}
                          className="underline text-teal"
                        >
                          {c.confirm}
                        </button>
                      ) : null}
                      {canCancelPo(po) ? (
                        <button
                          type="button"
                          onClick={() => void cancelPo(po.id)}
                          className="underline text-block"
                        >
                          {p.cancelPo}
                        </button>
                      ) : null}
                      {po.confirmed_at && !po.cancelled_at ? (
                        <button
                          type="button"
                          className="underline text-teal text-xs"
                          onClick={() => setTab("receive")}
                        >
                          {p.goToReceive}
                        </button>
                      ) : null}
                    </div>
                  </div>
                  <ul className="ml-2 space-y-1 border-l border-line pl-3">
                    {po.lines.map((line) => (
                      <li key={line.line_id} className="flex flex-wrap gap-2 justify-between">
                        <span className="code text-xs">
                          L{line.line_number} · {itemById[line.item_id]?.code ?? line.item_id.slice(0, 8)} ·{" "}
                          {line.qty_received}/{line.qty_ordered} {line.qty_uom}
                          {line.cancelled_at ? ` · ${c.cancelled}` : ` · ${line.line_status}`}
                        </span>
                        {!line.cancelled_at && po.status === "DRAFT" ? (
                          <button
                            type="button"
                            className="underline text-block"
                            onClick={() => void cancelLine(po.id, line.line_id)}
                          >
                            {p.cancelLine}
                          </button>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                  <PoReceipts purchaseOrderId={po.id} onError={setError} />
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}

      {tab === "receive" && canReceive ? (
        <div className="space-y-8" role="tabpanel">
          <p className="text-sm text-ink-muted leading-relaxed max-w-2xl">{p.receiveIntro}</p>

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
              <select
                name="purchase_order_line_id"
                required
                disabled={receivableLines.length === 0}
                className="w-full border border-line px-2.5 py-2 disabled:opacity-40"
              >
                <option value="">
                  {receivableLines.length === 0 ? p.noReceivableLines : p.confirmedPoLine}
                </option>
                {receivableLines.map(({ line, label }) => (
                  <option key={line.line_id} value={line.line_id}>
                    {label}
                  </option>
                ))}
              </select>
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
              className="sm:col-span-2 bg-teal text-surface-raised py-2 disabled:opacity-40"
            >
              {p.receiveLot}
            </button>
          </form>
        </div>
      ) : null}
    </div>
  );
}
