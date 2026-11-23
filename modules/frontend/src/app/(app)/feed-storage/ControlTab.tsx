"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";

import { FormField } from "@/components/FormField";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { allowedCountUnitsForBin, previewBaseWeight, type UnitOption } from "@/lib/feedStorage";
import type {
  BinNode,
  FeedBinStorage,
  FeedControlSignals,
  InventoryItem,
  SiteNode,
} from "@/lib/types";

type Props = {
  signals: FeedControlSignals | null;
  windowDays: number;
  onWindowDaysChange: (days: number) => void;
  bins: FeedBinStorage[];
  siteTree: SiteNode | null;
  units: UnitOption[];
  feedItems: InventoryItem[];
  itemsById: Map<string, InventoryItem>;
  onReload: () => Promise<void>;
  onError: (err: { title: string; guidance: string }) => void;
  onSuccess: (msg: string) => void;
};

function fmtNum(val: string | number | null | undefined, digits = 2): string {
  if (val == null || val === "") return "—";
  const n = Number(val);
  return Number.isFinite(n) ? n.toLocaleString(undefined, { maximumFractionDigits: digits }) : String(val);
}

function findBinNode(siteTree: SiteNode | null, binId: string): BinNode | null {
  if (!siteTree) return null;
  for (const barn of siteTree.barns) {
    for (const pen of barn.pens) {
      const bin = pen.bins.find((b) => b.id === binId);
      if (bin) return bin;
    }
  }
  return null;
}

export function ControlTab({
  signals,
  windowDays,
  onWindowDaysChange,
  bins,
  siteTree,
  units,
  feedItems,
  itemsById,
  onReload,
  onError,
  onSuccess,
}: Props) {
  const t = useMessages();
  const fs = t.feedStorage;

  const [countBinId, setCountBinId] = useState("");
  const [countItemId, setCountItemId] = useState("");
  const [countQty, setCountQty] = useState("");
  const [countUom, setCountUom] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (bins.length > 0 && !bins.some((b) => b.bin_id === countBinId)) {
      setCountBinId(bins[0].bin_id);
    }
  }, [bins, countBinId]);

  const countBinNode = useMemo(() => findBinNode(siteTree, countBinId), [countBinId, siteTree]);
  const selectedBinSummary = useMemo(
    () => bins.find((b) => b.bin_id === countBinId) ?? null,
    [bins, countBinId],
  );
  const candidateItems = useMemo(() => {
    const ids = new Set((selectedBinSummary?.items ?? []).map((i) => i.item_id));
    return ids.size > 0 ? feedItems.filter((i) => ids.has(i.id)) : feedItems;
  }, [feedItems, selectedBinSummary]);

  useEffect(() => {
    if (candidateItems.length > 0 && !candidateItems.some((i) => i.id === countItemId)) {
      setCountItemId(candidateItems[0].id);
    }
  }, [candidateItems, countItemId]);

  const selectedItem = itemsById.get(countItemId) ?? null;
  const allowedCountUnits = useMemo(
    () => allowedCountUnitsForBin(countBinNode, units, selectedItem),
    [countBinNode, selectedItem, units],
  );

  useEffect(() => {
    if (allowedCountUnits.length === 0) return;
    if (!allowedCountUnits.some((u) => u.code === countUom)) {
      setCountUom(allowedCountUnits[0].code);
    }
  }, [allowedCountUnits, countUom]);

  const preview = useMemo(() => {
    if (!selectedItem || !countQty || !countUom) return null;
    return previewBaseWeight({
      quantity: countQty,
      enteredUom: countUom,
      baseUom: selectedItem.base_uom,
      sackWeight: selectedItem.sack_weight,
      bulkDensity: selectedItem.bulk_density,
    });
  }, [countQty, countUom, selectedItem]);

  async function submitCount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!countBinId || !countItemId || !countQty || !countUom) return;
    setBusy(true);
    try {
      await apiFetch("counts/complete", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          bin_id: countBinId,
          lines: [
            {
              item_id: countItemId,
              counted_qty: countQty,
              quantity_uom: countUom,
            },
          ],
        },
      });
      setCountQty("");
      onSuccess(fs.countDone);
      await onReload();
    } catch (err) {
      onError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <label className="text-sm font-medium">{fs.controlWindowLabel}</label>
        <select
          value={String(windowDays)}
          onChange={(e) => onWindowDaysChange(Number(e.target.value))}
          className="vp-input min-h-9 px-2.5 py-1 text-sm"
        >
          {[7, 14, 30, 60, 90].map((days) => (
            <option key={days} value={String(days)}>
              {fs.controlWindowDays.replace("{days}", String(days))}
            </option>
          ))}
        </select>
      </div>

      <section className="vp-panel space-y-3">
        <h3 className="text-base font-semibold tracking-tight">{fs.controlRatiosHeading}</h3>
        {(signals?.item_signals ?? []).length === 0 ? (
          <p className="text-sm text-ink-muted">{fs.controlNoSignals}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-surface-sunken text-left text-xs">
                <tr>
                  <th className="px-3 py-2">{fs.controlColItem}</th>
                  <th className="px-3 py-2 text-right">{fs.controlColOnHand}</th>
                  <th className="px-3 py-2 text-right">{fs.controlColConsumed}</th>
                  <th className="px-3 py-2 text-right">{fs.controlColReceived}</th>
                  <th className="px-3 py-2 text-right">{fs.controlColAvgDaily}</th>
                  <th className="px-3 py-2 text-right">{fs.controlColCoverDays}</th>
                  <th className="px-3 py-2 text-right">{fs.controlColRatio}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/60">
                {(signals?.item_signals ?? []).map((row) => (
                  <tr key={`${row.site_id}-${row.item_id}`}>
                    <td className="px-3 py-2">
                      <span className="font-medium text-ink">{row.item_name}</span>
                      <span className="block code text-xs text-ink-muted">{row.item_code}</span>
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {fmtNum(row.on_hand_weight)} {row.weight_uom}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {fmtNum(row.consumed_weight)} {row.weight_uom}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {fmtNum(row.received_weight)} {row.weight_uom}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {fmtNum(row.avg_daily_consumed_weight)} {row.weight_uom}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">{fmtNum(row.cover_days, 1)}</td>
                    <td className="px-3 py-2 text-right tabular-nums font-medium">
                      {fmtNum(row.consumption_purchase_ratio, 3)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="vp-panel space-y-3">
          <h3 className="text-base font-semibold tracking-tight">{fs.controlOverReceiptsHeading}</h3>
          {(signals?.over_receipts ?? []).length === 0 ? (
            <p className="text-sm text-ink-muted">{fs.controlNoOverReceipts}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-surface-sunken text-left text-xs">
                  <tr>
                    <th className="px-2.5 py-2">{fs.controlColPo}</th>
                    <th className="px-2.5 py-2">{fs.controlColItem}</th>
                    <th className="px-2.5 py-2 text-right">{fs.controlColOrderedWeight}</th>
                    <th className="px-2.5 py-2 text-right">{fs.controlColReceivedWeight}</th>
                    <th className="px-2.5 py-2 text-right">{fs.controlColOverWeight}</th>
                    <th className="px-2.5 py-2 text-right">{fs.controlColOverSacks}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/60">
                  {(signals?.over_receipts ?? []).map((row) => (
                    <tr key={row.line_id}>
                      <td className="px-2.5 py-2 code text-xs">{row.po_number}</td>
                      <td className="px-2.5 py-2">{row.item_name}</td>
                      <td className="px-2.5 py-2 text-right tabular-nums">
                        {fmtNum(row.ordered_weight)} {row.weight_uom}
                      </td>
                      <td className="px-2.5 py-2 text-right tabular-nums">
                        {fmtNum(row.received_weight)} {row.weight_uom}
                      </td>
                      <td className="px-2.5 py-2 text-right tabular-nums text-warn font-semibold">
                        +{fmtNum(row.over_receipt_weight)} {row.weight_uom}
                      </td>
                      <td className="px-2.5 py-2 text-right tabular-nums">
                        {row.over_receipt_sacks != null ? `+${fmtNum(row.over_receipt_sacks, 1)}` : fs.notSet}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="vp-panel space-y-3">
          <h3 className="text-base font-semibold tracking-tight">{fs.controlVariancesHeading}</h3>
          {(signals?.count_variances ?? []).length === 0 ? (
            <p className="text-sm text-ink-muted">{fs.controlNoVariances}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-surface-sunken text-left text-xs">
                  <tr>
                    <th className="px-2.5 py-2">{fs.controlColBin}</th>
                    <th className="px-2.5 py-2">{fs.controlColItem}</th>
                    <th className="px-2.5 py-2 text-right">{fs.controlColExpected}</th>
                    <th className="px-2.5 py-2 text-right">{fs.controlColCounted}</th>
                    <th className="px-2.5 py-2 text-right">{fs.controlColVariance}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/60">
                  {(signals?.count_variances ?? []).map((row) => (
                    <tr key={`${row.count_id}-${row.item_id}`}>
                      <td className="px-2.5 py-2 code text-xs">{row.bin_code}</td>
                      <td className="px-2.5 py-2">{row.item_name}</td>
                      <td className="px-2.5 py-2 text-right tabular-nums">
                        {fmtNum(row.expected_weight)} {row.weight_uom}
                      </td>
                      <td className="px-2.5 py-2 text-right tabular-nums">
                        {fmtNum(row.counted_weight)} {row.weight_uom}
                      </td>
                      <td
                        className={`px-2.5 py-2 text-right tabular-nums font-semibold ${
                          Number(row.variance_weight) < 0 ? "text-block" : "text-teal-deep"
                        }`}
                      >
                        {fmtNum(row.variance_weight)} {row.weight_uom}
                        {row.variance_pct != null ? ` (${fmtNum(row.variance_pct, 1)}%)` : ""}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <form onSubmit={(e) => void submitCount(e)} className="vp-panel space-y-4 max-w-3xl">
        <header className="space-y-1">
          <h3 className="text-base font-semibold tracking-tight">{fs.countHeading}</h3>
          <p className="text-xs text-ink-muted leading-relaxed">{fs.countHelp}</p>
        </header>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <FormField label={fs.countBin}>
            <select
              required
              value={countBinId}
              onChange={(e) => setCountBinId(e.target.value)}
              className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
            >
              {bins.map((b) => (
                <option key={b.bin_id} value={b.bin_id}>
                  {b.bin_code} — {b.bin_name}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label={fs.countItem}>
            <select
              required
              value={countItemId}
              onChange={(e) => setCountItemId(e.target.value)}
              className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
            >
              {candidateItems.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.code} — {i.name}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label={fs.countQty}>
            <input
              required
              type="number"
              step="any"
              min="0"
              value={countQty}
              onChange={(e) => setCountQty(e.target.value)}
              className="vp-input w-full min-h-10 px-2.5 py-2 text-sm tabular-nums"
            />
          </FormField>
          <FormField label={fs.countUom}>
            <select
              required
              value={countUom}
              onChange={(e) => setCountUom(e.target.value)}
              className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
            >
              {allowedCountUnits.map((u) => (
                <option key={u.code} value={u.code}>
                  {u.code} — {u.name}
                </option>
              ))}
            </select>
          </FormField>
        </div>
        {preview ? (
          <p className={`text-xs ${preview.ok ? "text-teal-deep font-medium" : "text-block"}`}>
            {preview.ok
              ? fs.previewWillPost
                  .replace("{weight}", preview.weight)
                  .replace("{baseUom}", preview.baseUom)
                  .replace("{factor}", preview.factor)
              : preview.reason === "missing_sack_weight"
                ? fs.previewMissingSackWeight
                : preview.reason === "missing_bulk_density"
                  ? fs.previewMissingBulkDensity
                  : fs.previewNotConvertible}
          </p>
        ) : null}
        <button
          type="submit"
          disabled={busy || !countBinId || !countItemId || !countQty || !countUom}
          className="vp-btn-primary px-4 py-2 text-sm font-medium disabled:opacity-50"
        >
          {busy ? t.common.saving : fs.countSubmit}
        </button>
      </form>
    </div>
  );
}
