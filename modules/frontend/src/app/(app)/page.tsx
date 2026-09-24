"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import type { BinContents, InventoryItem, StockOnHand } from "@/lib/types";

type BinDue = {
  bin_id: string;
  last_closed_at: string;
  days_since_last_count: number;
};

export default function HomePage() {
  const t = useMessages();
  const c = t.common;
  const h = t.home;
  const { selectedBinId, settings } = useSelectedBin();
  const staleDays = settings.count_stale_days || 7;
  const [contents, setContents] = useState<BinContents | null>(null);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [itemMap, setItemMap] = useState<Record<string, InventoryItem>>({});
  const [onHand, setOnHand] = useState<StockOnHand | null>(null);
  const [binsDueCount, setBinsDueCount] = useState(0);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(
    null,
  );

  useEffect(() => {
    void (async () => {
      try {
        const due = await apiFetch<{ items: BinDue[] }>("counts/due", {
          searchParams: { stale_days: String(staleDays) },
        });
        setBinsDueCount(due.items?.length ?? 0);
      } catch {
        setBinsDueCount(0);
      }
    })();
  }, [staleDays]);

  useEffect(() => {
    if (!selectedBinId) {
      setContents(null);
      setOnHand(null);
      return;
    }
    void (async () => {
      try {
        const data = await apiFetch<BinContents>(
          `stock/bins/${selectedBinId}/contents`,
        );
        setContents(data);
        const list = await apiFetch<{ items: InventoryItem[] }>("items", {
          searchParams: { limit: "200" },
        });
        const map: Record<string, InventoryItem> = {};
        for (const item of list.items ?? []) map[item.id] = item;
        setItems(list.items ?? []);
        setItemMap(map);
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

  return (
    <div className="space-y-6 max-w-3xl">
      <header>
        <h2 className="text-3xl font-semibold text-ink">{h.title}</h2>
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{h.subtitle}</p>
      </header>

      {binsDueCount > 0 ? (
        <div className="vp-panel flex flex-wrap items-center justify-between gap-3 border-l-4 border-l-teal">
          <div>
            <p className="font-medium text-sm">{h.duePromptTitle}</p>
            <p className="text-sm text-ink-muted mt-0.5">
              {h.duePromptBody.replace("{count}", String(binsDueCount))}
            </p>
          </div>
          <Link
            href="/counts"
            className="bg-teal text-surface-raised px-3 py-2 text-sm shrink-0"
          >
            {h.duePromptCta}
          </Link>
        </div>
      ) : null}

      {!selectedBinId ? (
        <p className="text-ink-muted vp-panel">
          {h.selectBinPrompt}
        </p>
      ) : null}

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      {contents ? (
        <div className="vp-list">
          <div className="px-4 py-3 border-b border-line flex justify-between gap-4">
            <p className="font-medium">{h.binContents}</p>
            <p className="code text-xs text-ink-muted">{contents.bin_id}</p>
          </div>
          {contents.lines.length === 0 ? (
            <p className="px-4 py-6 text-ink-muted text-sm">{h.noPositiveLines}</p>
          ) : (
            <table className="w-full text-sm">
              <thead className="text-left text-ink-muted">
                <tr>
                  <th className="px-4 py-2 font-medium">{c.item}</th>
                  <th className="px-4 py-2 font-medium">{c.quantity}</th>
                  <th className="px-4 py-2 font-medium">{c.uom}</th>
                </tr>
              </thead>
              <tbody>
                {contents.lines.map((line) => (
                  <tr key={line.item_id} className="border-t border-line">
                    <td className="px-4 py-2">
                      <span className="code text-xs text-ink-muted">
                        {itemMap[line.item_id]?.code ?? line.item_id.slice(0, 8)}
                      </span>{" "}
                      {itemMap[line.item_id]?.name ?? h.itemFallback}
                    </td>
                    <td className="px-4 py-2 code">{line.quantity}</td>
                    <td className="px-4 py-2">{line.quantity_uom ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ) : null}

      <form
        onSubmit={lookupOnHand}
        className="grid sm:grid-cols-3 gap-3 vp-panel"
      >
        <p className="sm:col-span-3 font-medium">{h.lookupOnHand}</p>
        <select name="item_id" required className="sm:col-span-2 border border-line px-2 py-2">
          <option value="">{c.item}</option>
          {items.map((item) => (
            <option key={item.id} value={item.id}>
              {item.code} — {item.name}
            </option>
          ))}
        </select>
        <button type="submit" className="bg-teal text-surface-raised px-3 py-2">
          {c.query}
        </button>
        {onHand ? (
          <p className="sm:col-span-3 text-sm code">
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
