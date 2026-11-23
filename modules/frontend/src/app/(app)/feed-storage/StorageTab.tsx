"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";

import { FormField } from "@/components/FormField";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { allowedInboundUnitsForBin, previewBaseWeight, type UnitOption } from "@/lib/feedStorage";
import type {
  FeedBinStorage,
  FeedStorageMode,
  InventoryItem,
  SiteNode,
} from "@/lib/types";

type LotOption = {
  lot_id: string;
  item_id: string;
  lot_code: string;
  quantity_on_hand: string;
};

type Props = {
  effectiveMode: FeedStorageMode;
  weightUom: string;
  bins: FeedBinStorage[];
  siteTree: SiteNode | null;
  units: UnitOption[];
  itemsById: Map<string, InventoryItem>;
  canTransfer: boolean;
  onReload: () => Promise<void>;
  onError: (err: { title: string; guidance: string }) => void;
  onSuccess: (msg: string) => void;
};

function fmtNum(val: string | number | null | undefined, digits = 2): string {
  if (val == null || val === "") return "—";
  const n = Number(val);
  return Number.isFinite(n) ? n.toLocaleString(undefined, { maximumFractionDigits: digits }) : String(val);
}

function findBinNode(siteTree: SiteNode | null, binId: string) {
  if (!siteTree) return null;
  for (const barn of siteTree.barns) {
    for (const pen of barn.pens) {
      const match = pen.bins.find((b) => b.id === binId);
      if (match) return match;
    }
  }
  return null;
}

export function StorageTab({
  effectiveMode,
  weightUom,
  bins,
  siteTree,
  units,
  itemsById,
  canTransfer,
  onReload,
  onError,
  onSuccess,
}: Props) {
  const t = useMessages();
  const fs = t.feedStorage;

  const sackBins = useMemo(() => bins.filter((b) => b.storage_kind === "sack_storage"), [bins]);
  const hopperBins = useMemo(() => bins.filter((b) => b.storage_kind === "hopper"), [bins]);
  const generalBins = useMemo(
    () => bins.filter((b) => b.storage_kind !== "sack_storage" && b.storage_kind !== "hopper"),
    [bins],
  );

  const [sourceBinId, setSourceBinId] = useState("");
  const [destBinId, setDestBinId] = useState("");
  const [itemId, setItemId] = useState("");
  const [lotId, setLotId] = useState("");
  const [lots, setLots] = useState<LotOption[]>([]);
  const [lotsLoading, setLotsLoading] = useState(false);
  const [qty, setQty] = useState("");
  const [uom, setUom] = useState("sack");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (sackBins.length > 0 && !sackBins.some((b) => b.bin_id === sourceBinId)) {
      setSourceBinId(sackBins[0].bin_id);
    }
    if (hopperBins.length > 0 && !hopperBins.some((b) => b.bin_id === destBinId)) {
      setDestBinId(hopperBins[0].bin_id);
    }
  }, [destBinId, hopperBins, sackBins, sourceBinId]);

  const sourceBin = useMemo(
    () => sackBins.find((b) => b.bin_id === sourceBinId) ?? null,
    [sackBins, sourceBinId],
  );

  useEffect(() => {
    if (!sourceBin) {
      setItemId("");
      return;
    }
    if (!sourceBin.items.some((i) => i.item_id === itemId)) {
      setItemId(sourceBin.items[0]?.item_id ?? "");
    }
  }, [itemId, sourceBin]);

  useEffect(() => {
    if (!sourceBinId || !itemId) {
      setLots([]);
      setLotId("");
      return;
    }
    let cancelled = false;
    setLotsLoading(true);
    apiFetch<{ lots: LotOption[] }>(`stock/bins/${sourceBinId}/lots`, {
      searchParams: { item_id: itemId },
    })
      .then((res) => {
        if (cancelled) return;
        const rows = res.lots ?? [];
        setLots(rows);
        setLotId(rows[0]?.lot_id ?? "");
      })
      .catch(() => {
        if (!cancelled) {
          setLots([]);
          setLotId("");
        }
      })
      .finally(() => {
        if (!cancelled) setLotsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [itemId, sourceBinId]);

  const selectedItem = itemsById.get(itemId) ?? null;
  const destBinNode = findBinNode(siteTree, destBinId);
  const allowedTransferUnits = useMemo(
    () => allowedInboundUnitsForBin(destBinNode, units, selectedItem),
    [destBinNode, selectedItem, units],
  );

  useEffect(() => {
    if (allowedTransferUnits.length === 0) return;
    if (!allowedTransferUnits.some((u) => u.code === uom)) {
      setUom(allowedTransferUnits[0].code);
    }
  }, [allowedTransferUnits, uom]);

  const preview = useMemo(() => {
    if (!selectedItem || !qty) return null;
    return previewBaseWeight({
      quantity: qty,
      enteredUom: uom,
      baseUom: selectedItem.base_uom,
      sackWeight: selectedItem.sack_weight,
      bulkDensity: selectedItem.bulk_density,
    });
  }, [qty, selectedItem, uom]);

  async function onSubmitTransfer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!sourceBinId || !destBinId || !itemId || !lotId || !qty || !uom) return;
    setBusy(true);
    try {
      const init = await apiFetch<{ transfer_id: string }>("transfers", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          item_id: itemId,
          lot_id: lotId,
          source_bin_id: sourceBinId,
          destination_bin_id: destBinId,
          quantity: qty,
          quantity_uom: uom,
        },
      });
      const completed = await apiFetch<{ destination_lot_id?: string | null }>(
        `transfers/${init.transfer_id}/complete`,
        {
          method: "POST",
          idempotencyKey: newIdempotencyKey(),
          body: {},
        },
      );
      setQty("");
      onSuccess(
        fs.transferDone.replace(
          "{childLot}",
          completed.destination_lot_id ? completed.destination_lot_id.slice(0, 8) : "—",
        ),
      );
      await onReload();
    } catch (err) {
      onError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  function renderBinItems(bin: FeedBinStorage) {
    if (bin.items.length === 0) {
      return <p className="text-xs text-ink-muted">{fs.emptyBinItems}</p>;
    }
    return (
      <ul className="divide-y divide-line/60 text-sm">
        {bin.items.map((item) => (
          <li key={item.item_id} className="py-2 flex flex-col gap-1">
            <div className="flex items-baseline justify-between gap-2">
              <span className="font-medium text-ink">
                <span className="code text-xs text-ink-muted mr-1.5">{item.item_code}</span>
                {item.item_name}
              </span>
              <span className="font-semibold tabular-nums whitespace-nowrap">
                {fmtNum(item.weight_in_tenant_uom)} {weightUom}
              </span>
            </div>
            {bin.storage_kind === "sack_storage" ? (
              <p className="text-xs text-ink-muted">
                {item.sack_count
                  ? fs.sackSummary
                      .replace("{whole}", String(item.sack_count.whole_sacks))
                      .replace("{open}", fmtNum(item.sack_count.open_remainder))
                      .replaceAll("{uom}", item.base_uom)
                      .replace("{sackWeight}", fmtNum(item.sack_count.sack_weight))
                  : fs.sackSummaryMissingWeight}
              </p>
            ) : null}
          </li>
        ))}
      </ul>
    );
  }

  return (
    <div className="space-y-6">
      {effectiveMode !== "hoppers" ? (
        <section className="space-y-3">
          <h3 className="text-base font-semibold tracking-tight">{fs.sackBinsHeading}</h3>
          {sackBins.length === 0 ? (
            <p className="text-sm text-ink-muted">{fs.noBinsForMode}</p>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {sackBins.map((bin) => (
                <article key={bin.bin_id} className="vp-panel space-y-2">
                  <header className="flex items-baseline justify-between gap-2 border-b border-line/60 pb-2">
                    <div>
                      <p className="font-semibold text-ink">{bin.bin_name}</p>
                      <p className="code text-xs text-ink-muted">{bin.bin_code}</p>
                    </div>
                    <span className="text-sm font-semibold tabular-nums text-teal-deep">
                      {fmtNum(bin.total_weight)} {bin.weight_uom}
                    </span>
                  </header>
                  {renderBinItems(bin)}
                </article>
              ))}
            </div>
          )}
        </section>
      ) : null}

      {effectiveMode !== "sacks" ? (
        <section className="space-y-3">
          <h3 className="text-base font-semibold tracking-tight">{fs.hopperBinsHeading}</h3>
          {hopperBins.length === 0 ? (
            <p className="text-sm text-ink-muted">{fs.noBinsForMode}</p>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {hopperBins.map((bin) => {
                const hl = bin.hopper_level;
                const fillNum = hl?.fill_pct != null ? Math.min(100, Math.max(0, Number(hl.fill_pct))) : 0;
                return (
                  <article key={bin.bin_id} className="vp-panel space-y-2.5">
                    <header className="flex items-baseline justify-between gap-2 border-b border-line/60 pb-2">
                      <div>
                        <p className="font-semibold text-ink">{bin.bin_name}</p>
                        <p className="code text-xs text-ink-muted">
                          {bin.bin_code}
                          {hl?.capacity_uom ? ` · ${hl.capacity_uom}` : ""}
                        </p>
                      </div>
                      <span className="text-sm font-semibold tabular-nums text-teal-deep">
                        {fmtNum(bin.total_weight)} {bin.weight_uom}
                      </span>
                    </header>

                    {hl ? (
                      <div className="space-y-1.5">
                        {hl.fill_available && hl.level != null && hl.capacity != null ? (
                          <>
                            <div className="h-2 w-full rounded-sm bg-surface-sunken overflow-hidden">
                              <div
                                className="h-full bg-teal transition-all"
                                style={{ width: `${fillNum}%` }}
                              />
                            </div>
                            <p className="text-xs font-medium tabular-nums text-ink">
                              {fs.hopperLevel
                                .replace("{level}", fmtNum(hl.level, 1))
                                .replace("{capacity}", fmtNum(hl.capacity, 1))
                                .replace("{uom}", hl.capacity_uom ?? "")
                                .replace("{pct}", fmtNum(hl.fill_pct, 1))}
                            </p>
                          </>
                        ) : (
                          <p className="vp-callout-warn px-2.5 py-1.5 text-xs">
                            {fs.hopperFillUnavailable.replace(
                              "{count}",
                              String(hl.missing_density_item_ids.length),
                            )}
                          </p>
                        )}
                        {hl.mixed_items > 1 ? (
                          <p className="vp-callout-warn px-2.5 py-1.5 text-xs">
                            {fs.hopperMixedWarning.replace("{count}", String(hl.mixed_items))}
                          </p>
                        ) : null}
                      </div>
                    ) : null}

                    {renderBinItems(bin)}
                  </article>
                );
              })}
            </div>
          )}
        </section>
      ) : null}

      {generalBins.length > 0 ? (
        <section className="space-y-3">
          <h3 className="text-base font-semibold tracking-tight">{fs.generalBinsHeading}</h3>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {generalBins.map((bin) => (
              <article key={bin.bin_id} className="vp-panel space-y-2">
                <header className="flex items-baseline justify-between gap-2 border-b border-line/60 pb-2">
                  <div>
                    <p className="font-semibold text-ink">{bin.bin_name}</p>
                    <p className="code text-xs text-ink-muted">{bin.bin_code}</p>
                  </div>
                  <span className="text-sm font-semibold tabular-nums text-teal-deep">
                    {fmtNum(bin.total_weight)} {bin.weight_uom}
                  </span>
                </header>
                {renderBinItems(bin)}
              </article>
            ))}
          </div>
        </section>
      ) : null}

      {effectiveMode === "both" && canTransfer && sackBins.length > 0 && hopperBins.length > 0 ? (
        <form onSubmit={(e) => void onSubmitTransfer(e)} className="vp-panel space-y-4">
          <header className="space-y-1">
            <h3 className="text-base font-semibold tracking-tight">{fs.transferHeading}</h3>
            <p className="text-xs text-ink-muted leading-relaxed">{fs.transferHelp}</p>
          </header>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <FormField label={fs.transferSourceBin}>
              <select
                required
                value={sourceBinId}
                onChange={(e) => setSourceBinId(e.target.value)}
                className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
              >
                {sackBins.map((b) => (
                  <option key={b.bin_id} value={b.bin_id}>
                    {b.bin_code} — {b.bin_name}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label={fs.transferItem}>
              <select
                required
                value={itemId}
                onChange={(e) => setItemId(e.target.value)}
                className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
              >
                {(sourceBin?.items ?? []).map((item) => (
                  <option key={item.item_id} value={item.item_id}>
                    {item.item_code} — {item.item_name}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label={fs.transferLot}>
              <select
                required
                value={lotId}
                disabled={lotsLoading || lots.length === 0}
                onChange={(e) => setLotId(e.target.value)}
                className="vp-input w-full min-h-10 px-2.5 py-2 text-sm code"
              >
                <option value="">{lotsLoading ? "…" : lots.length === 0 ? fs.transferNoLots : fs.transferSelectLot}</option>
                {lots.map((l) => (
                  <option key={l.lot_id} value={l.lot_id}>
                    {l.lot_code} ({fmtNum(l.quantity_on_hand)} kg)
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label={fs.transferDestBin}>
              <select
                required
                value={destBinId}
                onChange={(e) => setDestBinId(e.target.value)}
                className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
              >
                {hopperBins.map((b) => (
                  <option key={b.bin_id} value={b.bin_id}>
                    {b.bin_code} — {b.bin_name}
                    {b.hopper_level?.capacity_uom ? ` (${b.hopper_level.capacity_uom})` : ""}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label={fs.consumeQty}>
              <input
                required
                type="number"
                step="any"
                min="0.000001"
                value={qty}
                onChange={(e) => setQty(e.target.value)}
                className="vp-input w-full min-h-10 px-2.5 py-2 text-sm tabular-nums"
              />
            </FormField>
            <FormField label={fs.consumeUom}>
              <select
                required
                value={uom}
                onChange={(e) => setUom(e.target.value)}
                className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
              >
                {allowedTransferUnits.map((u) => (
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
            disabled={busy || !lotId || !qty}
            className="vp-btn-primary px-4 py-2 text-sm font-medium disabled:opacity-50"
          >
            {busy ? t.common.saving : fs.transferSubmit}
          </button>
        </form>
      ) : null}
    </div>
  );
}
