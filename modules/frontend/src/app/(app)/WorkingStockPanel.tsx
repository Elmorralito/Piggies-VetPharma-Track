"use client";

import { FormEvent, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import type { BinContents, InventoryItem, StockOnHand } from "@/lib/types";

type Props = {
  /** Hide the section title when a parent already labels the panel. */
  showHeader?: boolean;
};

/** Location-scoped on-hand panel for the dashboard rail. */
export function WorkingStockPanel({ showHeader = true }: Props) {
  const t = useMessages();
  const c = t.common;
  const h = t.home;
  const { selectedBinId } = useSelectedBin();
  const [contents, setContents] = useState<BinContents | null>(null);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [itemMap, setItemMap] = useState<Record<string, InventoryItem>>({});
  const [onHand, setOnHand] = useState<StockOnHand | null>(null);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const list = await apiFetch<{ items: InventoryItem[] }>("items", {
          searchParams: { limit: "200" },
        });
        const map: Record<string, InventoryItem> = {};
        for (const item of list.items ?? []) map[item.id] = item;
        setItems(list.items ?? []);
        setItemMap(map);
      } catch (err) {
        setError(formatApiError(err));
      }
    })();
  }, []);

  useEffect(() => {
    if (!selectedBinId) {
      setContents(null);
      setOnHand(null);
      return;
    }
    void (async () => {
      try {
        const data = await apiFetch<BinContents>(`stock/bins/${selectedBinId}/contents`);
        setContents(data);
        setError(null);
      } catch (err) {
        setError(formatApiError(err));
      }
    })();
  }, [selectedBinId]);

  async function lookupOnHand(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedBinId) {
      setError({
        title: c.binRequiredTitle,
        guidance: h.binRequiredGuidanceQuery,
      });
      return;
    }
    const form = new FormData(event.currentTarget);
    try {
      const result = await apiFetch<StockOnHand>("stock/on-hand", {
        searchParams: {
          item_id: String(form.get("item_id")),
          bin_id: selectedBinId,
        },
      });
      setOnHand(result);
      setError(null);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  const lineCount = contents?.lines.length ?? 0;
  const canQuery = Boolean(selectedBinId) && items.length > 0;

  return (
    <div className="space-y-3">
      {showHeader ? (
        <header className="space-y-1">
          <h3 id="home-stock-heading" className="text-base font-semibold tracking-tight">
            {h.stockSectionTitle}
          </h3>
          <p className="text-xs text-ink-muted leading-relaxed">{h.stockSectionSubtitle}</p>
        </header>
      ) : (
        <p className="text-xs text-ink-muted leading-relaxed">{h.stockSectionSubtitle}</p>
      )}

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      {!selectedBinId ? (
        <p className="vp-panel text-sm text-ink-muted py-3">{h.selectBinPrompt}</p>
      ) : null}

      {contents ? (
        <div className="vp-list">
          <div className="px-3 py-2.5 border-b border-line flex items-baseline justify-between gap-2">
            <p className="font-medium text-sm">{h.binContents}</p>
            <p className="text-xs text-ink-muted tabular-nums">
              {h.stockLineCount.replace("{count}", String(lineCount))}
            </p>
          </div>
          {lineCount === 0 ? (
            <p className="px-3 py-4 text-ink-muted text-sm">{h.noPositiveLines}</p>
          ) : (
            <ul className="divide-y divide-line max-h-[min(22rem,50vh)] overflow-y-auto">
              {contents.lines.map((line) => (
                <li
                  key={line.item_id}
                  className="px-3 py-2 flex items-start justify-between gap-3 text-sm"
                >
                  <div className="min-w-0">
                    <p className="code text-[11px] text-ink-muted truncate">
                      {itemMap[line.item_id]?.code ?? line.item_id.slice(0, 8)}
                    </p>
                    <p className="truncate">
                      {itemMap[line.item_id]?.name ?? h.itemFallback}
                    </p>
                  </div>
                  <p className="shrink-0 tabular-nums code text-right">
                    {line.quantity}
                    <span className="text-ink-muted font-sans text-xs ml-1">
                      {line.quantity_uom ?? ""}
                    </span>
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}

      <form onSubmit={lookupOnHand} className="vp-panel space-y-2.5 py-3">
        <p className="font-medium text-sm">{h.lookupOnHand}</p>
        <p className="text-xs text-ink-muted">{h.lookupOnHandHelp}</p>
        <label className="block space-y-1">
          <span className="sr-only">{c.item}</span>
          <select
            name="item_id"
            required
            disabled={!canQuery}
            className="w-full border border-line px-2 py-2 text-sm disabled:opacity-60"
          >
            <option value="">{items.length ? h.selectItem : h.itemsLoading}</option>
            {items.map((item) => (
              <option key={item.id} value={item.id}>
                {item.code} — {item.name}
              </option>
            ))}
          </select>
        </label>
        <button
          type="submit"
          disabled={!canQuery}
          className="w-full bg-teal text-surface-raised px-3 py-2 text-sm disabled:opacity-60"
        >
          {c.query}
        </button>
        {onHand ? (
          <p className="text-xs code text-ink-muted">
            {h.onHandResult
              .replace("{code}", itemMap[onHand.item_id]?.code ?? onHand.item_id.slice(0, 8))
              .replace("{binId}", onHand.bin_id.slice(0, 8))
              .replace("{qty}", onHand.quantity)
              .replace("{uom}", onHand.quantity_uom ?? "")}
          </p>
        ) : null}
      </form>
    </div>
  );
}
