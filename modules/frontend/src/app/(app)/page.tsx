"use client";

import { FormEvent, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { apiFetch, formatApiError } from "@/lib/api";
import type { BinContents, InventoryItem, StockOnHand } from "@/lib/types";

export default function HomePage() {
  const { selectedBinId } = useSelectedBin();
  const [contents, setContents] = useState<BinContents | null>(null);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [itemMap, setItemMap] = useState<Record<string, InventoryItem>>({});
  const [onHand, setOnHand] = useState<StockOnHand | null>(null);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(
    null,
  );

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
        title: "Bin required",
        guidance: "Select a bin in the location spine before querying on-hand.",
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
        <h2 className="text-3xl font-semibold text-ink">Site home</h2>
        <p className="text-ink-muted mt-1">
          Derived on-hand for the selected bin. Balances come from the append-only ledger.
        </p>
      </header>

      {!selectedBinId ? (
        <p className="text-ink-muted border border-line bg-surface px-4 py-3">
          Select a bin in the location spine to see contents.
        </p>
      ) : null}

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      {contents ? (
        <div className="border border-line bg-surface-raised">
          <div className="px-4 py-3 border-b border-line flex justify-between gap-4">
            <p className="font-medium">Bin contents</p>
            <p className="code text-xs text-ink-muted">{contents.bin_id}</p>
          </div>
          {contents.lines.length === 0 ? (
            <p className="px-4 py-6 text-ink-muted text-sm">
              No positive on-hand lines. Receive a purchase-order line to stock this bin.
            </p>
          ) : (
            <table className="w-full text-sm">
              <thead className="text-left text-ink-muted">
                <tr>
                  <th className="px-4 py-2 font-medium">Item</th>
                  <th className="px-4 py-2 font-medium">Quantity</th>
                  <th className="px-4 py-2 font-medium">UoM</th>
                </tr>
              </thead>
              <tbody>
                {contents.lines.map((line) => (
                  <tr key={line.item_id} className="border-t border-line">
                    <td className="px-4 py-2">
                      <span className="code text-xs text-ink-muted">
                        {itemMap[line.item_id]?.code ?? line.item_id.slice(0, 8)}
                      </span>{" "}
                      {itemMap[line.item_id]?.name ?? "Item"}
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
        className="grid sm:grid-cols-3 gap-3 border border-line bg-surface p-4"
      >
        <p className="sm:col-span-3 font-medium">Lookup stock on-hand</p>
        <select name="item_id" required className="sm:col-span-2 border border-line px-2 py-2">
          <option value="">Item</option>
          {items.map((item) => (
            <option key={item.id} value={item.id}>
              {item.code} — {item.name}
            </option>
          ))}
        </select>
        <button type="submit" className="bg-teal text-surface-raised px-3 py-2">
          Query
        </button>
        {onHand ? (
          <p className="sm:col-span-3 text-sm code">
            {itemMap[onHand.item_id]?.code ?? onHand.item_id.slice(0, 8)} @ bin{" "}
            {onHand.bin_id.slice(0, 8)} = {onHand.quantity} {onHand.quantity_uom ?? ""}
          </p>
        ) : null}
      </form>
    </div>
  );
}
