"use client";


import { Select } from "@/components/Select";
import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useEffect, useId, useMemo, useRef, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { apiFetch, formatApiError } from "@/lib/api";
import { formatDate } from "@/lib/formatDate";
import { getInventoryItems, getSuppliers } from "@/lib/referenceData";
import { locationLabel } from "@/lib/locationLabel";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import type { InventoryItem } from "@/lib/types";

type PoHit = {
  purchase_order_id: string;
  po_number: string;
  status: string;
  destination_site_id: string;
  destination_site_label: string;
  supplier_id: string;
  supplier_label: string;
  supplier_invoice_ref: string | null;
  invoice_date: string | null;
  receipt_backed: boolean;
  cancelled_at: string | null;
};

type CorrectionResult = {
  correction_id: string;
  purchase_order_id: string;
  fields_changed: string[];
};

type PoLine = {
  line_id: string;
  line_number: number;
  item_id: string;
  item_code: string;
  item_name: string;
  qty_ordered: string;
  qty_received: string;
  qty_uom: string;
  unit_cost: string;
  currency: string;
  cancelled_at: string | null;
  can_edit_pricing: boolean;
  can_adjust_qty: boolean;
  can_cancel_line: boolean;
  can_substitute_item: boolean;
};

export default function PurchaseOrderCorrectionPanel({
  initialQuery = "",
}: {
  initialQuery?: string;
}) {
  const t = useMessages();
  const { locale } = useLocale();
  const lg = t.ledger;
  const p = t.procurement;
  const listboxId = useId();
  const searchRef = useRef<HTMLInputElement>(null);
  const lineCorrectionMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, string | boolean | null>, unknown>((body, idempotencyKey) =>
      apiFetch("ledger/purchase-order-line-corrections", { method: "POST", idempotencyKey, body }),
    ),
  });
  const lifecycleMutation = useMutation({
    mutationFn: idempotentMutation<
      {
        path: "ledger/purchase-order-soft-deletes" | "ledger/purchase-order-restores";
        body: { purchase_order_id: string; reason: string };
      },
      CorrectionResult
    >(({ path, body }, idempotencyKey) =>
      apiFetch<CorrectionResult>(path, { method: "POST", idempotencyKey, body }),
    ),
  });
  const correctionMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, string | null>, CorrectionResult>((body, idempotencyKey) =>
      apiFetch<CorrectionResult>("ledger/purchase-order-corrections", { method: "POST", idempotencyKey, body }),
    ),
  });
  // A ref, not state: two submits in one render cycle would each get a fresh key and post twice.
  const submitLock = useRef(false);
  const { auth, sites } = useSelectedBin();
  const queryClient = useQueryClient();
  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [result, setResult] = useState<CorrectionResult | null>(null);
  const [query, setQuery] = useState(() => initialQuery.trim());
  const [debouncedQuery, setDebouncedQuery] = useState(() => initialQuery.trim());
  const [selected, setSelected] = useState<PoHit | null>(null);
  const [reason, setReason] = useState("");
  const [siteId, setSiteId] = useState("");
  const [supplierId, setSupplierId] = useState("");
  const [invoiceDate, setInvoiceDate] = useState("");
  const [invoiceRef, setInvoiceRef] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [lineDrafts, setLineDrafts] = useState<Record<string, PoLine>>({});
  const [lineCancelFlags, setLineCancelFlags] = useState<Record<string, boolean>>({});
  const [lineSaving, setLineSaving] = useState<string | null>(null);
  const [lifecycleBusy, setLifecycleBusy] = useState(false);

  const referenceQuery = useQuery({
    queryKey: keys.resource("ledger-po-reference").list(),
    queryFn: async () => {
      const [supplierRows, itemRows] = await Promise.all([getSuppliers(), getInventoryItems()]);
      return { suppliers: supplierRows, items: itemRows };
    },
  });
  const suppliers = useMemo(
    () => referenceQuery.data?.suppliers ?? [],
    [referenceQuery.data?.suppliers],
  );
  const catalogItems = useMemo(
    () => (referenceQuery.data?.items ?? []) as InventoryItem[],
    [referenceQuery.data?.items],
  );

  const editableSites = sites.filter((site) => site.is_active !== false);
  const isSoftDeleted = Boolean(selected?.cancelled_at);
  const editableSuppliers = suppliers.filter((s) => s.is_active !== false);
  const activeItems = catalogItems.filter((item) => item.is_active !== false);

  useEffect(() => {
    const seed = initialQuery.trim();
    if (!seed) return;
    setQuery(seed);
    searchRef.current?.focus();
  }, [initialQuery]);

  useEffect(() => {
    const handle = window.setTimeout(() => setDebouncedQuery(query.trim()), 280);
    return () => window.clearTimeout(handle);
  }, [query]);

  const skipPoSearch = Boolean(
    selected &&
      (debouncedQuery === selected.purchase_order_id || debouncedQuery === selected.po_number),
  );
  const poSearchQuery = useQuery({
    queryKey: [...keys.resource("ledger-purchase-orders").list(), debouncedQuery],
    enabled: debouncedQuery.length >= 2 && !skipPoSearch && !selected,
    queryFn: ({ signal }) =>
      apiFetch<{ items: PoHit[] }>("ledger/purchase-orders", {
        searchParams: { q: debouncedQuery, limit: "20" },
        signal,
      }),
  });
  const hits = selected || debouncedQuery.length < 2 ? [] : (poSearchQuery.data?.items ?? []);
  const searching = poSearchQuery.isFetching;
  useEffect(() => {
    if (!poSearchQuery.error) return;
    setError(formatApiError(poSearchQuery.error));
  }, [poSearchQuery.error]);
  useEffect(() => {
    if (poSearchQuery.isSuccess) setError(null);
  }, [poSearchQuery.isSuccess, poSearchQuery.dataUpdatedAt]);

  const poLinesQuery = useQuery({
    queryKey: keys.resource("ledger-purchase-order-lines").detail(selected?.purchase_order_id ?? ""),
    enabled: Boolean(selected?.purchase_order_id),
    queryFn: async () => {
      const body = await apiFetch<{ items: PoLine[] }>(
        `ledger/purchase-orders/${selected!.purchase_order_id}/lines`,
      );
      return body.items ?? [];
    },
  });
  const lines = useMemo(() => poLinesQuery.data ?? [], [poLinesQuery.data]);

  useEffect(() => {
    if (!selected) return;
    setSiteId(selected.destination_site_id);
    setSupplierId(selected.supplier_id);
    setInvoiceDate(selected.invoice_date ?? "");
    setInvoiceRef(selected.supplier_invoice_ref ?? "");
  }, [selected]);

  useEffect(() => {
    if (!selected) {
      setLineDrafts({});
      setLineCancelFlags({});
      return;
    }
    if (!poLinesQuery.data) return;
    const draft: Record<string, PoLine> = {};
    for (const line of poLinesQuery.data) draft[line.line_id] = { ...line };
    setLineDrafts(draft);
    setLineCancelFlags({});
  }, [selected, poLinesQuery.data]);

  function pickHit(hit: PoHit) {
    setSelected(hit);
    setQuery(hit.receipt_backed ? hit.po_number.slice(0, 16) + "…" : hit.po_number);
    searchRef.current?.blur();
  }

  function clearSelection() {
    setSelected(null);
    setQuery("");
    setReason("");
    setLineDrafts({});
    setLineCancelFlags({});
    searchRef.current?.focus();
  }

  async function saveLine(lineId: string) {
    if (!selected || reason.trim().length < 3) {
      setError({ title: lg.poReasonRequiredTitle, guidance: lg.poReasonRequiredGuidance });
      return;
    }
    const draft = lineDrafts[lineId];
    const orig = lines.find((row) => row.line_id === lineId);
    if (!draft || !orig) return;
    const body: Record<string, string | boolean | null> = {
      purchase_order_line_id: lineId,
      reason: reason.trim(),
    };
    if (draft.qty_ordered !== orig.qty_ordered) body.qty_ordered = draft.qty_ordered;
    if (draft.unit_cost !== orig.unit_cost) body.unit_cost = draft.unit_cost;
    if (draft.currency !== orig.currency) body.currency = draft.currency;
    if (draft.qty_uom !== orig.qty_uom) body.qty_uom = draft.qty_uom;
    if (orig.can_substitute_item && draft.item_id !== orig.item_id) body.item_id = draft.item_id;
    if (orig.can_cancel_line && lineCancelFlags[lineId]) body.cancel_line = true;
    if (Object.keys(body).length <= 2) {
      setError({ title: lg.poNoChangesTitle, guidance: lg.poLineNoChangesGuidance });
      return;
    }
    setLineSaving(lineId);
    setError(null);
    try {
      await lineCorrectionMutation.mutateAsync(body);
      const refreshed = await apiFetch<{ items: PoLine[] }>(
        `ledger/purchase-orders/${selected.purchase_order_id}/lines`,
      );
      const items = refreshed.items ?? [];
      queryClient.setQueryData(
        keys.resource("ledger-purchase-order-lines").detail(selected.purchase_order_id),
        items,
      );
      const nextDraft: Record<string, PoLine> = {};
      for (const line of items) nextDraft[line.line_id] = { ...line };
      setLineDrafts(nextDraft);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setLineSaving(null);
    }
  }

  async function runLifecycle(path: "ledger/purchase-order-soft-deletes" | "ledger/purchase-order-restores") {
    if (!selected) {
      setError({ title: lg.poSearchRequiredTitle, guidance: lg.poSearchRequiredGuidance });
      return;
    }
    if (reason.trim().length < 3) {
      setError({ title: lg.poReasonRequiredTitle, guidance: lg.poReasonRequiredGuidance });
      return;
    }
    setLifecycleBusy(true);
    setError(null);
    setResult(null);
    try {
      const response = await lifecycleMutation.mutateAsync({
        path,
        body: {
          purchase_order_id: selected.purchase_order_id,
          reason: reason.trim(),
        },
      });
      setResult(response);
      const refreshedHits = await apiFetch<{ items: PoHit[] }>("ledger/purchase-orders", {
        searchParams: { q: selected.po_number, limit: "20" },
      });
      const hit =
        refreshedHits.items?.find((row) => row.purchase_order_id === selected.purchase_order_id) ??
        null;
      if (hit) {
        setSelected(hit);
        setQuery(hit.receipt_backed ? hit.po_number.slice(0, 16) + "…" : hit.po_number);
      } else if (path.endsWith("soft-deletes")) {
        setSelected({
          ...selected,
          cancelled_at: new Date().toISOString(),
          status: "CANCELLED",
        });
      } else {
        setSelected({ ...selected, cancelled_at: null });
      }
      const refreshed = await apiFetch<{ items: PoLine[] }>(
        `ledger/purchase-orders/${selected.purchase_order_id}/lines`,
      );
      const items = refreshed.items ?? [];
      queryClient.setQueryData(
        keys.resource("ledger-purchase-order-lines").detail(selected.purchase_order_id),
        items,
      );
      const nextDraft: Record<string, PoLine> = {};
      for (const line of items) nextDraft[line.line_id] = { ...line };
      setLineDrafts(nextDraft);
      setLineCancelFlags({});
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setLifecycleBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitLock.current) return;
    setError(null);
    setResult(null);
    if (!selected) {
      setError({ title: lg.poSearchRequiredTitle, guidance: lg.poSearchRequiredGuidance });
      return;
    }
    if (isSoftDeleted) {
      setError({ title: lg.poSoftDeletedBlockedTitle, guidance: lg.poSoftDeletedBlockedGuidance });
      return;
    }
    if (reason.trim().length < 3) {
      setError({ title: lg.poReasonRequiredTitle, guidance: lg.poReasonRequiredGuidance });
      return;
    }
    const body: Record<string, string | null> = {
      purchase_order_id: selected.purchase_order_id,
      reason: reason.trim(),
    };
    if (siteId && siteId !== selected.destination_site_id) {
      body.destination_site_id = siteId;
    }
    if (supplierId && supplierId !== selected.supplier_id) {
      body.supplier_id = supplierId;
    }
    const dateNorm = invoiceDate.trim();
    const priorDate = selected.invoice_date ?? "";
    if (dateNorm !== priorDate) {
      body.invoice_date = dateNorm || null;
    }
    const refNorm = invoiceRef.trim();
    const priorRef = selected.supplier_invoice_ref ?? "";
    if (refNorm !== priorRef) {
      body.supplier_invoice_ref = refNorm || null;
    }
    if (Object.keys(body).length <= 2) {
      setError({ title: lg.poNoChangesTitle, guidance: lg.poNoChangesGuidance });
      return;
    }
    submitLock.current = true;
    setSubmitting(true);
    try {
      const response = await correctionMutation.mutateAsync(body);
      setResult(response);
      clearSelection();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      submitLock.current = false;
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-4 vp-panel">
      <div>
        <p className="font-medium">{lg.poFormTitle}</p>
        <p className="text-sm text-ink-muted mt-1">{lg.poFormHint}</p>
      </div>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      {result ? (
        <div className="vp-list px-4 py-3 text-sm space-y-1">
          <p className="font-medium text-teal-deep">{lg.poCorrectionPosted}</p>
          <p className="code text-xs">
            {lg.poCorrectionIdPrefix} {result.correction_id}
          </p>
          <p className="text-xs text-ink-muted">{result.fields_changed.join(", ")}</p>
        </div>
      ) : null}

      <FormField label={lg.poSearchLabel} description={lg.poSearchHelp}>
        <div className="relative">
          <input
            ref={searchRef}
            type="search"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setSelected(null);
            }}
            placeholder={lg.poSearchPlaceholder}
            autoComplete="off"
            role="combobox"
            aria-expanded={hits.length > 0}
            aria-controls={listboxId}
            className="w-full border border-line px-2.5 py-2"
          />
          {searching ? <p className="text-xs text-ink-muted mt-1.5">{lg.searching}</p> : null}
          {hits.length > 0 ? (
            <ul
              id={listboxId}
              role="listbox"
              className="absolute z-20 mt-1 max-h-72 w-full overflow-auto border border-line bg-surface-raised shadow-[var(--shadow-soft)]"
            >
              {hits.map((hit) => (
                <li
                  key={hit.purchase_order_id}
                  role="option"
                  aria-selected={selected?.purchase_order_id === hit.purchase_order_id}
                >
                  <button
                    type="button"
                    onClick={() => pickHit(hit)}
                    className="w-full text-left px-3 py-2.5 text-sm border-b border-line/70 last:border-0 hover:bg-teal-soft/60"
                  >
                    <span className="font-medium block">
                      {hit.receipt_backed ? (
                        <span className="font-mono text-xs">{hit.po_number.slice(0, 12)}…</span>
                      ) : (
                        hit.po_number
                      )}{" "}
                      · {hit.supplier_label}
                    </span>
                    <span className="text-xs text-ink-muted block mt-0.5">
                      {hit.cancelled_at ? `${lg.poSoftDeletedBadge} · ` : ""}
                      {hit.status} · {hit.destination_site_label}
                      {hit.invoice_date ? ` · ${formatDate(hit.invoice_date, locale)}` : ""}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </FormField>

      {selected ? (
        <div className="grid gap-3 rounded border border-teal/30 bg-teal-soft/20 px-3 py-3 text-sm">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <p className="font-medium">
              {lg.poSelectedTitle}
              {isSoftDeleted ? (
                <span className="ml-2 text-xs font-normal text-block">{lg.poSoftDeletedBadge}</span>
              ) : null}
            </p>
            <button type="button" className="text-xs underline text-ink-muted" onClick={clearSelection}>
              {lg.clearSelection}
            </button>
          </div>
          <p className="code text-xs break-all">{selected.po_number}</p>
          {isSoftDeleted ? (
            <p className="text-sm text-ink-muted text-pretty leading-relaxed">{lg.poSoftDeletedHint}</p>
          ) : null}
          <dl className="grid gap-3 sm:grid-cols-2">
            <FormField label={p.destinationSite}>
              <Select
                value={siteId}
                onChange={(event) => setSiteId(event.target.value)}
                disabled={isSoftDeleted}
                className="w-full border border-line px-2 py-1.5 disabled:opacity-50"
              >
                {editableSites.map((site) => (
                  <option key={site.id} value={site.id}>
                    {locationLabel(site)}
                  </option>
                ))}
              </Select>
              {selected.receipt_backed && siteId !== selected.destination_site_id ? (
                <p className="text-xs text-amber-800 mt-1.5">{lg.poSiteChangeReceiptWarning}</p>
              ) : null}
            </FormField>
            <FormField label={p.supplierOption}>
              <Select
                value={supplierId}
                onChange={(event) => setSupplierId(event.target.value)}
                disabled={isSoftDeleted}
                className="w-full border border-line px-2 py-1.5 disabled:opacity-50"
              >
                {editableSuppliers.map((supplier) => (
                  <option key={supplier.id} value={supplier.id}>
                    {supplier.code} — {supplier.name}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField label={p.supplierInvoiceRef}>
              <input
                value={invoiceRef}
                onChange={(event) => setInvoiceRef(event.target.value)}
                disabled={isSoftDeleted}
                className="w-full border border-line px-2 py-1.5 disabled:opacity-50"
              />
            </FormField>
            <FormField label={p.purchaseDate} description={p.purchaseDateHelp}>
              <input
                type="date"
                value={invoiceDate}
                onChange={(event) => setInvoiceDate(event.target.value)}
                disabled={isSoftDeleted}
                className="w-full border border-line px-2 py-1.5 disabled:opacity-50"
              />
            </FormField>
          </dl>
          <FormField label={lg.poReasonLabel} description={lg.poReasonHelp}>
            <textarea
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              rows={3}
              className="w-full border border-line px-2 py-1.5 min-h-[4.5rem]"
              required
              minLength={3}
            />
          </FormField>
          <div className="flex flex-wrap gap-2 border-t border-line/70 pt-3">
            {!isSoftDeleted ? (
              <button
                type="button"
                className="border border-block/60 bg-block-soft/40 text-block px-3 py-1.5 text-sm disabled:opacity-40"
                disabled={lifecycleBusy || submitting}
                onClick={() => void runLifecycle("ledger/purchase-order-soft-deletes")}
              >
                {lifecycleBusy ? lg.poPostWorking : lg.poSoftDelete}
              </button>
            ) : (
              <button
                type="button"
                className="border border-teal/50 bg-teal-soft/40 text-teal-deep px-3 py-1.5 text-sm disabled:opacity-40"
                disabled={lifecycleBusy || submitting}
                onClick={() => void runLifecycle("ledger/purchase-order-restores")}
              >
                {lifecycleBusy ? lg.poPostWorking : lg.poRestore}
              </button>
            )}
            <p className="text-xs text-ink-muted self-center max-w-prose">{lg.poLifecycleHelp}</p>
          </div>
          {lines.length > 0 && !isSoftDeleted ? (
            <div className="space-y-3 border-t border-line/70 pt-3">
              <p className="font-medium">{lg.poLinesTitle}</p>
              <p className="text-xs text-ink-muted">{lg.poLinesHint}</p>
              <ul className="space-y-3">
                {lines.map((line) => {
                  const draft = lineDrafts[line.line_id] ?? line;
                  const cancelled = Boolean(line.cancelled_at);
                  return (
                    <li key={line.line_id} className="border border-line/80 px-2 py-2 space-y-2">
                      <p className="text-sm font-medium">
                        L{line.line_number} · {line.item_code} {line.item_name}
                        {cancelled ? ` · ${lg.poLineCancelledBadge}` : ""}
                      </p>
                      <p className="text-xs text-ink-muted font-mono">
                        {lg.poLineReceivedPrefix} {line.qty_received} / {line.qty_ordered}{" "}
                        {line.qty_uom}
                      </p>
                      {line.can_substitute_item && !cancelled ? (
                        <FormField label={lg.poLineItemLabel} description={lg.poLineItemHelp}>
                          <Select
                            value={draft.item_id}
                            onChange={(e) =>
                              setLineDrafts((prev) => ({
                                ...prev,
                                [line.line_id]: { ...draft, item_id: e.target.value },
                              }))
                            }
                            className="w-full border border-line px-2 py-1.5 text-sm"
                          >
                            {!activeItems.some((item) => item.id === draft.item_id) ? (
                              <option value={draft.item_id}>
                                {line.item_code} — {line.item_name}
                              </option>
                            ) : null}
                            {activeItems.map((item) => (
                              <option key={item.id} value={item.id}>
                                {item.code} — {item.name}
                              </option>
                            ))}
                          </Select>
                        </FormField>
                      ) : null}
                      {line.can_adjust_qty && !cancelled ? (
                        <FormField label={p.linesColumn}>
                          <input
                            value={draft.qty_ordered}
                            onChange={(e) =>
                              setLineDrafts((prev) => ({
                                ...prev,
                                [line.line_id]: { ...draft, qty_ordered: e.target.value },
                              }))
                            }
                            className="w-full border border-line px-2 py-1 font-mono text-sm"
                          />
                        </FormField>
                      ) : null}
                      {line.can_edit_pricing && !cancelled ? (
                        <div className="grid gap-2 sm:grid-cols-3">
                          <input
                            value={draft.unit_cost}
                            onChange={(e) =>
                              setLineDrafts((prev) => ({
                                ...prev,
                                [line.line_id]: { ...draft, unit_cost: e.target.value },
                              }))
                            }
                            className="border border-line px-2 py-1 font-mono text-sm"
                            aria-label={lg.poLineUnitCost}
                          />
                          <input
                            value={draft.currency}
                            onChange={(e) =>
                              setLineDrafts((prev) => ({
                                ...prev,
                                [line.line_id]: { ...draft, currency: e.target.value.toUpperCase() },
                              }))
                            }
                            className="border border-line px-2 py-1 font-mono text-sm"
                            aria-label={lg.poLineCurrency}
                          />
                          <input
                            value={draft.qty_uom}
                            onChange={(e) =>
                              setLineDrafts((prev) => ({
                                ...prev,
                                [line.line_id]: { ...draft, qty_uom: e.target.value },
                              }))
                            }
                            className="border border-line px-2 py-1 font-mono text-sm"
                            aria-label={lg.poLineUom}
                          />
                        </div>
                      ) : null}
                      {line.can_cancel_line && !cancelled ? (
                        <label className="flex items-center gap-2 text-xs">
                          <input
                            type="checkbox"
                            checked={Boolean(lineCancelFlags[line.line_id])}
                            onChange={(e) =>
                              setLineCancelFlags((prev) => ({
                                ...prev,
                                [line.line_id]: e.target.checked,
                              }))
                            }
                          />
                          {lg.poLineCancelCheckbox}
                        </label>
                      ) : null}
                      {!cancelled ? (
                        <button
                          type="button"
                          className="text-xs border border-line px-2 py-1"
                          disabled={lineSaving === line.line_id}
                          onClick={() => void saveLine(line.line_id)}
                        >
                          {lineSaving === line.line_id ? lg.poPostWorking : lg.poLineSave}
                        </button>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}

      <button
        type="submit"
        disabled={!selected || submitting || isSoftDeleted || lifecycleBusy}
        className="vp-btn-primary px-4 py-2 justify-self-start disabled:opacity-40"
      >
        {submitting ? lg.poPostWorking : lg.poPostCorrection}
      </button>
    </form>
  );
}
