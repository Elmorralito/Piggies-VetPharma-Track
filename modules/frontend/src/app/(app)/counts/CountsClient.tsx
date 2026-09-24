"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { itemOptionLabel, itemSecondaryBits, itemShortLabel } from "@/lib/itemLabel";
import { optionalIsoDateTime } from "@/lib/optionalIsoDateTime";
import type { InventoryItem } from "@/lib/types";

type CountLine = {
  line_id: string;
  item_id: string;
  counted_qty: string;
  expected_qty?: string | null;
  quantity_uom: string;
  variance?: string | null;
  adjustment_transaction_id?: string | null;
};

type Count = {
  count_id: string;
  status: string;
  bin_id: string;
  lines?: CountLine[];
};

type UnadjustedException = {
  count_id: string;
  line_id: string;
  bin_id: string;
  item_id: string;
  counted_qty: string;
  expected_qty: string;
  variance: string;
  quantity_uom: string;
  closed_at: string;
};

type BinDue = {
  bin_id: string;
  last_closed_at: string;
  days_since_last_count: number;
};

type ApproverCandidate = {
  user_id: string;
  email: string;
  display_name: string;
};

type DraftLine = {
  key: string;
  item_id: string;
  counted_qty: string;
};

function hasAdjustableVariance(line: CountLine): boolean {
  if (line.adjustment_transaction_id) return false;
  if (line.variance == null || line.variance === "") return false;
  const value = Number(line.variance);
  return Number.isFinite(value) && value !== 0;
}

function formatAge(
  iso: string,
  labels: { daysAgo: string; hoursAgo: string },
): string {
  const closed = new Date(iso).getTime();
  if (!Number.isFinite(closed)) return "—";
  const ms = Date.now() - closed;
  const hours = Math.max(0, Math.floor(ms / (1000 * 60 * 60)));
  if (hours < 48) return labels.hoursAgo.replace("{hours}", String(hours));
  const days = Math.floor(hours / 24);
  return labels.daysAgo.replace("{days}", String(days));
}

function newDraftKey(): string {
  return `d-${Math.random().toString(36).slice(2, 10)}`;
}

export default function CountsClient() {
  const t = useMessages();
  const c = t.common;
  const ct = t.counts;
  const searchParams = useSearchParams();
  const filterItemId = searchParams.get("item_id");
  const { selectedBinId, auth, selectBin, settings } = useSelectedBin();
  const staleDays = settings.count_stale_days || 7;
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [counts, setCounts] = useState<Count[]>([]);
  const [exceptions, setExceptions] = useState<UnadjustedException[]>([]);
  const [binsDue, setBinsDue] = useState<BinDue[]>([]);
  const [approvers, setApprovers] = useState<ApproverCandidate[]>([]);
  const [approverId, setApproverId] = useState("");
  const [draftLines, setDraftLines] = useState<DraftLine[]>([
    { key: newDraftKey(), item_id: "", counted_qty: "" },
  ]);
  const [previewItemId, setPreviewItemId] = useState("");
  const [onHandQty, setOnHandQty] = useState<string | null>(null);
  const [onHandUom, setOnHandUom] = useState<string | null>(null);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const itemsById = useMemo(() => {
    const map = new Map<string, InventoryItem>();
    for (const item of items) map.set(item.id, item);
    return map;
  }, [items]);

  const previewItem = previewItemId ? itemsById.get(previewItemId) : undefined;
  const filterItem = filterItemId ? itemsById.get(filterItemId) : undefined;
  const canSubmitCount =
    Boolean(selectedBinId) &&
    draftLines.some((line) => line.item_id && line.counted_qty.trim() !== "");

  const visibleCounts = useMemo(() => {
    if (!filterItemId) return counts;
    return counts
      .map((count) => ({
        ...count,
        lines: (count.lines ?? []).filter((line) => line.item_id === filterItemId),
      }))
      .filter((count) => (count.lines ?? []).length > 0);
  }, [counts, filterItemId]);

  async function reload() {
    try {
      const [i, list, exc, due] = await Promise.all([
        apiFetch<{ items: InventoryItem[] }>("items", { searchParams: { limit: "200" } }),
        apiFetch<{ items: Count[] }>("counts", { searchParams: { limit: "50" } }),
        apiFetch<{ items: UnadjustedException[] }>("counts/exceptions", {
          searchParams: { limit: "50" },
        }),
        apiFetch<{ items: BinDue[] }>("counts/due", {
          searchParams: { limit: "50" },
        }),
      ]);
      setItems(i.items ?? []);
      setExceptions(exc.items ?? []);
      setBinsDue(due.items ?? []);
      const details = await Promise.all(
        (list.items ?? []).map((summary) =>
          apiFetch<Count>(`counts/${summary.count_id}`),
        ),
      );
      setCounts(details);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  useEffect(() => {
    void reload();
  }, []);

  useEffect(() => {
    if (filterItemId) {
      setDraftLines([{ key: newDraftKey(), item_id: filterItemId, counted_qty: "" }]);
      setPreviewItemId(filterItemId);
    }
  }, [filterItemId]);

  useEffect(() => {
    if (!selectedBinId) {
      setApprovers([]);
      setApproverId("");
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const data = await apiFetch<{ items: ApproverCandidate[] }>("counts/approvers", {
          searchParams: { bin_id: selectedBinId },
        });
        if (!cancelled) {
          setApprovers(data.items ?? []);
          setApproverId((current) => {
            if (current && (data.items ?? []).some((a) => a.user_id === current)) return current;
            return "";
          });
        }
      } catch {
        if (!cancelled) {
          setApprovers([]);
          setApproverId("");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selectedBinId]);

  useEffect(() => {
    if (!selectedBinId || !previewItemId) {
      setOnHandQty(null);
      setOnHandUom(null);
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const data = await apiFetch<{ quantity: string; quantity_uom?: string | null }>(
          "stock/on-hand",
          {
            searchParams: {
              item_id: previewItemId,
              bin_id: selectedBinId,
            },
          },
        );
        if (!cancelled) {
          setOnHandQty(data.quantity);
          setOnHandUom(data.quantity_uom ?? previewItem?.base_uom ?? null);
        }
      } catch {
        if (!cancelled) {
          setOnHandQty(null);
          setOnHandUom(null);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selectedBinId, previewItemId, previewItem?.base_uom]);

  function resolveApproverId(): string | null {
    if (approverId) return approverId;
    return auth.user_id || null;
  }

  async function completeCount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    if (!selectedBinId) {
      setError({ title: ct.binRequiredTitle, guidance: ct.binRequiredGuidance });
      return;
    }
    const lines = draftLines
      .filter((line) => line.item_id && line.counted_qty.trim() !== "")
      .map((line) => {
        const item = itemsById.get(line.item_id);
        return {
          item_id: line.item_id,
          counted_qty: line.counted_qty.trim(),
          quantity_uom: item?.base_uom || "ea",
        };
      });
    if (lines.length === 0) {
      setError({ title: ct.binRequiredTitle, guidance: ct.itemHelp });
      return;
    }
    const form = new FormData(event.currentTarget);
    const occurredAt = optionalIsoDateTime(form.get("occurred_at"));
    const approvedBy = resolveApproverId();
    try {
      const result = await apiFetch<{
        adjusted: boolean;
        within_tolerance?: boolean;
        needs_approver?: boolean;
        count: Count;
      }>("counts/complete", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          bin_id: selectedBinId,
          lines,
          ...(occurredAt ? { occurred_at: occurredAt } : {}),
          ...(approvedBy ? { approved_by_user_id: approvedBy } : {}),
        },
      });
      if (result.adjusted) setMessage(ct.completedAdjusted);
      else if (result.needs_approver) setMessage(ct.completedNeedsApprover);
      else if (result.within_tolerance) setMessage(ct.completedWithinTolerance);
      else setMessage(ct.completedOk);
      if (filterItemId) {
        setDraftLines([{ key: newDraftKey(), item_id: filterItemId, counted_qty: "" }]);
        setPreviewItemId(filterItemId);
      } else {
        setDraftLines([{ key: newDraftKey(), item_id: "", counted_qty: "" }]);
        setPreviewItemId("");
      }
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function closeCount(id: string) {
    try {
      await apiFetch(`counts/${id}/close`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      setMessage(ct.closedMessage);
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function adjustLine(countId: string, lineId: string, reasonCode: string) {
    const approvedBy = resolveApproverId();
    if (!approvedBy) {
      setError({
        title: ct.approverRequiredTitle,
        guidance: ct.approverRequiredGuidance,
      });
      return;
    }
    try {
      await apiFetch(`counts/${countId}/lines/${lineId}/adjust`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          reason_code: reasonCode || "PHYSICAL_COUNT",
          approved_by_user_id: approvedBy,
        },
      });
      setMessage(ct.varianceAdjusted);
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  function updateDraft(key: string, patch: Partial<DraftLine>) {
    setDraftLines((rows) =>
      rows.map((row) => (row.key === key ? { ...row, ...patch } : row)),
    );
    if (patch.item_id) setPreviewItemId(patch.item_id);
  }

  function addDraftLine() {
    setDraftLines((rows) => [...rows, { key: newDraftKey(), item_id: "", counted_qty: "" }]);
  }

  function removeDraftLine(key: string) {
    setDraftLines((rows) => (rows.length <= 1 ? rows : rows.filter((row) => row.key !== key)));
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <header>
        <h2 className="text-3xl font-bold tracking-tight">{ct.title}</h2>
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{ct.subtitle}</p>
        {filterItemId ? (
          <p className="mt-2 text-sm text-ink-muted">
            {ct.filteredByItem}{" "}
            <span className="text-ink">
              {filterItem ? itemShortLabel(filterItem, filterItemId) : filterItemId.slice(0, 8)}
            </span>
            {" · "}
            <Link href="/counts" className="underline text-teal">
              {ct.clearItemFilter}
            </Link>
          </p>
        ) : null}
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <section className="space-y-4 vp-panel px-4 py-3">
        <h3 className="font-medium">{ct.reliabilityTitle}</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <p className="text-sm font-medium">{ct.exceptionsTitle}</p>
            <p className="text-xs text-ink-muted">{ct.exceptionsHint}</p>
            {exceptions.length === 0 ? (
              <p className="text-sm text-ink-muted">{ct.exceptionsEmpty}</p>
            ) : (
              <ul className="divide-y divide-line border border-line">
                {exceptions.map((row) => {
                  const item = itemsById.get(row.item_id);
                  return (
                    <li
                      key={row.line_id}
                      className="px-3 py-2 text-xs flex flex-wrap gap-2 justify-between items-center"
                    >
                      <span>
                        <span className="code">{row.bin_id.slice(0, 8)}</span>
                        {" · "}
                        <Link
                          href={`/catalog/items/${row.item_id}`}
                          className="underline text-teal"
                        >
                          {itemShortLabel(item, row.item_id)}
                        </Link>
                        {` · ${ct.varLabel} ${row.variance} ${row.quantity_uom}`}
                        {` · ${ct.ageLabel} ${formatAge(row.closed_at, ct)}`}
                      </span>
                      <span className="flex gap-2">
                        <button
                          type="button"
                          className="underline text-teal"
                          onClick={() => selectBin(row.bin_id)}
                        >
                          {ct.useBin}
                        </button>
                        <button
                          type="button"
                          className="underline text-teal"
                          onClick={() =>
                            void adjustLine(row.count_id, row.line_id, "PHYSICAL_COUNT")
                          }
                        >
                          {ct.adjustVariance}
                        </button>
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
          <div className="space-y-2">
            <p className="text-sm font-medium">{ct.dueTitle}</p>
            <p className="text-xs text-ink-muted">
              {ct.dueHint.replace("{days}", String(staleDays))}
            </p>
            {binsDue.length === 0 ? (
              <p className="text-sm text-ink-muted">
                {ct.dueEmpty.replace("{days}", String(staleDays))}
              </p>
            ) : (
              <ul className="divide-y divide-line border border-line">
                {binsDue.map((row) => (
                  <li
                    key={row.bin_id}
                    className="px-3 py-2 text-xs flex flex-wrap gap-2 justify-between items-center"
                  >
                    <span>
                      <span className="code">{row.bin_id.slice(0, 8)}</span>
                      {` · ${ct.lastClosed} ${formatAge(row.last_closed_at, ct)}`}
                      {` · ${ct.daysAgo.replace("{days}", String(row.days_since_last_count))}`}
                    </span>
                    <button
                      type="button"
                      className="underline text-teal"
                      onClick={() => selectBin(row.bin_id)}
                    >
                      {ct.useBin}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </section>

      <form onSubmit={completeCount} className="grid gap-4 vp-panel">
        <div className="space-y-3">
          <p className="font-medium text-sm">{ct.linesTitle}</p>
          {draftLines.map((line, index) => {
            const item = itemsById.get(line.item_id);
            return (
              <div key={line.key} className="grid sm:grid-cols-3 gap-3 items-end">
                <FormField label={c.item} description={index === 0 ? ct.itemHelp : " "}>
                  <select
                    required
                    value={line.item_id}
                    onChange={(e) => updateDraft(line.key, { item_id: e.target.value })}
                    className="w-full border border-line px-2.5 py-2"
                  >
                    <option value="">{c.item}</option>
                    {items.map((i) => (
                      <option key={i.id} value={i.id}>
                        {itemOptionLabel(i)}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField
                  label={ct.countedQtyPlaceholder}
                  description={index === 0 ? ct.countedQtyHelp : " "}
                >
                  <input
                    required
                    type="number"
                    step="any"
                    min="0"
                    value={line.counted_qty}
                    onChange={(e) => updateDraft(line.key, { counted_qty: e.target.value })}
                    placeholder={ct.countedQtyPlaceholder}
                    className="w-full border border-line px-2.5 py-2"
                  />
                </FormField>
                <div className="flex gap-2 items-end">
                  <FormField label={c.uom} description={index === 0 ? ct.uomFromItemHelp : " "}>
                    <div className="w-full border border-line px-2.5 py-2 bg-surface-raised/60 text-ink-muted select-none">
                      {item?.base_uom || "—"}
                    </div>
                  </FormField>
                  {draftLines.length > 1 ? (
                    <button
                      type="button"
                      className="underline text-teal text-sm mb-2 whitespace-nowrap"
                      onClick={() => removeDraftLine(line.key)}
                    >
                      {ct.removeLine}
                    </button>
                  ) : null}
                </div>
              </div>
            );
          })}
          <button type="button" className="underline text-teal text-sm" onClick={addDraftLine}>
            {ct.addLine}
          </button>
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <FormField label={ct.occurredAtOptional} description={ct.occurredAtHelp}>
            <input name="occurred_at" type="datetime-local" className="w-full border border-line px-2.5 py-2" />
          </FormField>
          <FormField label={ct.approverLabel} description={ct.approverHelp}>
            <select
              value={approverId}
              onChange={(e) => setApproverId(e.target.value)}
              className="w-full border border-line px-2.5 py-2"
            >
              <option value="">{ct.approverSelf}</option>
              {approvers
                .filter((a) => a.user_id !== auth.user_id)
                .map((a) => (
                  <option key={a.user_id} value={a.user_id}>
                    {a.display_name} ({a.email})
                  </option>
                ))}
            </select>
          </FormField>
        </div>

        {previewItem ? (
          <div className="border border-line bg-surface-raised/40 px-3 py-2.5 text-sm space-y-1.5">
            <p className="font-medium">{previewItem.name}</p>
            <p className="text-xs text-ink-muted">
              <span className="code">{previewItem.code}</span>
              {" · "}
              {itemSecondaryBits(previewItem).join(" · ")}
            </p>
            {onHandQty != null ? (
              <p className="text-xs text-ink-muted">
                {ct.onHandLabel}:{" "}
                <span className="font-medium text-ink">
                  {onHandQty}
                  {onHandUom ? ` ${onHandUom}` : ""}
                </span>
                {" · "}
                {ct.onHandInfoHint}
              </p>
            ) : selectedBinId ? (
              <p className="text-xs text-ink-muted">{ct.onHandLoading}</p>
            ) : null}
          </div>
        ) : null}

        <button
          type="submit"
          disabled={!canSubmitCount}
          className="bg-teal text-surface-raised disabled:opacity-40 justify-self-start px-4 py-2"
        >
          {ct.completeCount}
        </button>
      </form>

      <ul className="vp-list divide-y divide-line">
        {visibleCounts.length === 0 ? (
          <li className="px-4 py-3 text-sm text-ink-muted">
            {filterItemId ? ct.noCountsForItem : ct.noCountsYet}
          </li>
        ) : (
          visibleCounts.map((count) => (
            <li key={count.count_id} className="px-4 py-3 text-sm space-y-2">
              <div className="flex justify-between text-sm gap-3">
                <span className="code text-xs">
                  {count.count_id.slice(0, 8)} · {count.status}
                </span>
                {count.status !== "closed" ? (
                  <button
                    type="button"
                    className="underline text-teal"
                    onClick={() => void closeCount(count.count_id)}
                  >
                    {ct.close}
                  </button>
                ) : null}
              </div>
              {(count.lines ?? []).length > 0 ? (
                <ul className="ml-2 space-y-2 border-l border-line pl-3">
                  {(count.lines ?? []).map((line) => {
                    const item = itemsById.get(line.item_id);
                    return (
                      <li
                        key={line.line_id}
                        className="flex flex-wrap gap-2 justify-between items-center"
                      >
                        <span className="text-xs">
                          <Link
                            href={`/catalog/items/${line.item_id}`}
                            className="underline text-teal code"
                          >
                            {itemShortLabel(item, line.item_id)}
                          </Link>
                          {` · ${ct.countedLabel} ${line.counted_qty}`}
                          {line.expected_qty != null
                            ? ` · ${ct.expectedLabel} ${line.expected_qty}`
                            : ""}
                          {line.variance != null ? ` · ${ct.varLabel} ${line.variance}` : ""}{" "}
                          {line.quantity_uom}
                          {line.adjustment_transaction_id ? ` · ${ct.adjustedLabel}` : ""}
                        </span>
                        {count.status === "closed" && hasAdjustableVariance(line) ? (
                          <button
                            type="button"
                            className="underline text-teal"
                            onClick={() =>
                              void adjustLine(count.count_id, line.line_id, "PHYSICAL_COUNT")
                            }
                          >
                            {ct.adjustVariance}
                          </button>
                        ) : null}
                      </li>
                    );
                  })}
                </ul>
              ) : null}
            </li>
          ))
        )}
      </ul>
    </div>
  );
}
