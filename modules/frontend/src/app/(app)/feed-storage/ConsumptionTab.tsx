"use client";


import { Select } from "@/components/Select";
import { idempotentMutation } from "@papita/web-data";
import { useMutation } from "@tanstack/react-query";
import { FormEvent, useEffect, useMemo, useState } from "react";

import { FeedWeightPreview } from "@/components/FeedWeightPreview";
import { FormField } from "@/components/FormField";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { allowedConsumeUnitsForBin, findBinInTree, type UnitOption } from "@/lib/feedStorage";
import type { FeedBinStorage, InventoryItem, SiteNode } from "@/lib/types";

type LotOption = {
  lot_id: string;
  lot_code: string;
  quantity_on_hand: string;
};

type Props = {
  bins: FeedBinStorage[];
  siteTree: SiteNode | null;
  units: UnitOption[];
  feedItems: InventoryItem[];
  itemsById: Map<string, InventoryItem>;
  fefoEnabled: boolean;
  onReload: () => Promise<void>;
  onError: (err: { title: string; guidance: string }) => void;
  onSuccess: (msg: string) => void;
};

export function ConsumptionTab({
  bins,
  siteTree,
  units,
  feedItems,
  itemsById,
  fefoEnabled,
  onReload,
  onError,
  onSuccess,
}: Props) {
  const t = useMessages();
  const fs = t.feedStorage;

  const [binId, setBinId] = useState("");
  const [itemId, setItemId] = useState("");
  const [lotId, setLotId] = useState("");
  const [lots, setLots] = useState<LotOption[]>([]);
  const [qty, setQty] = useState("");
  const [uom, setUom] = useState("");

  const consumeMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, unknown>, unknown>((body, idempotencyKey) =>
      apiFetch("stock/consume", { method: "POST", idempotencyKey, body }),
    ),
    onSuccess: () => {
      setQty("");
      onSuccess(fs.consumeSuccess);
      void onReload();
    },
    onError: (err) => onError(formatApiError(err)),
  });
  const busy = consumeMutation.isPending;

  useEffect(() => {
    if (bins.length > 0 && !bins.some((b) => b.bin_id === binId)) {
      setBinId(bins[0].bin_id);
    }
  }, [binId, bins]);

  const selectedSummaryBin = useMemo(() => bins.find((b) => b.bin_id === binId) ?? null, [binId, bins]);
  const selectedBinNode = useMemo(() => findBinInTree(siteTree, binId), [binId, siteTree]);

  const candidateItems = useMemo(() => {
    const inBinIds = new Set((selectedSummaryBin?.items ?? []).map((i) => i.item_id));
    if (inBinIds.size > 0) {
      return feedItems.filter((i) => inBinIds.has(i.id));
    }
    return feedItems;
  }, [feedItems, selectedSummaryBin]);

  useEffect(() => {
    if (candidateItems.length > 0 && !candidateItems.some((i) => i.id === itemId)) {
      setItemId(candidateItems[0].id);
    }
  }, [candidateItems, itemId]);

  const selectedItem = itemsById.get(itemId) ?? null;

  const allowedUnits = useMemo(
    () => allowedConsumeUnitsForBin(selectedBinNode, units, selectedItem),
    [selectedBinNode, selectedItem, units],
  );

  useEffect(() => {
    if (allowedUnits.length === 0) return;
    if (!allowedUnits.some((u) => u.code === uom)) {
      setUom(allowedUnits[0].code);
    }
  }, [allowedUnits, uom]);

  useEffect(() => {
    if (fefoEnabled || !binId || !itemId) {
      setLots([]);
      setLotId("");
      return;
    }
    let cancelled = false;
    apiFetch<{ lots: LotOption[] }>(`stock/bins/${binId}/lots`, { searchParams: { item_id: itemId } })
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
      });
    return () => {
      cancelled = true;
    };
  }, [binId, fefoEnabled, itemId]);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!binId || !itemId || !qty || !uom) return;
    consumeMutation.mutate({
      bin_id: binId,
      lines: [
        {
          item_id: itemId,
          quantity: qty,
          quantity_uom: uom,
          ...(fefoEnabled ? {} : { lot_id: lotId }),
        },
      ],
    });
  }

  return (
    <form onSubmit={(e) => void onSubmit(e)} className="vp-panel space-y-4 max-w-3xl">
      <header className="space-y-1">
        <h3 className="text-base font-semibold tracking-tight">{fs.consumeHeading}</h3>
        <p className="text-xs text-ink-muted leading-relaxed">{fs.consumeHelp}</p>
      </header>

      <div className="grid gap-4 sm:grid-cols-2">
        <FormField label={fs.consumeBin}>
          <Select
            required
            value={binId}
            onChange={(e) => setBinId(e.target.value)}
            className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
          >
            {bins.map((b) => (
              <option key={b.bin_id} value={b.bin_id}>
                {b.bin_code} — {b.bin_name} ({b.storage_kind})
              </option>
            ))}
          </Select>
        </FormField>

        <FormField label={fs.consumeItem}>
          <Select
            required
            value={itemId}
            onChange={(e) => setItemId(e.target.value)}
            className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
          >
            {candidateItems.map((i) => (
              <option key={i.id} value={i.id}>
                {i.code} — {i.name}
              </option>
            ))}
          </Select>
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
          <Select
            required
            value={uom}
            onChange={(e) => setUom(e.target.value)}
            className="vp-input w-full min-h-10 px-2.5 py-2 text-sm"
          >
            {allowedUnits.map((u) => (
              <option key={u.code} value={u.code}>
                {u.code} — {u.name}
              </option>
            ))}
          </Select>
        </FormField>

        {!fefoEnabled ? (
          <FormField label={fs.consumeLot}>
            <Select
              required
              value={lotId}
              onChange={(e) => setLotId(e.target.value)}
              className="vp-input w-full min-h-10 px-2.5 py-2 text-sm code"
            >
              {lots.map((l) => (
                <option key={l.lot_id} value={l.lot_id}>
                  {l.lot_code} ({l.quantity_on_hand})
                </option>
              ))}
            </Select>
          </FormField>
        ) : null}
      </div>

      <FeedWeightPreview quantity={qty} enteredUom={uom} item={selectedItem} />

      <button
        type="submit"
        disabled={busy || !binId || !itemId || !qty || !uom || (!fefoEnabled && !lotId)}
        className="vp-btn-primary px-4 py-2 text-sm font-medium disabled:opacity-50"
      >
        {busy ? t.common.saving : fs.consumeSubmit}
      </button>
    </form>
  );
}
