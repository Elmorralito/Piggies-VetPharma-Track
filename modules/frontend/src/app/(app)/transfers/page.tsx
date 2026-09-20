"use client";

import { FormEvent, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import type { InventoryItem } from "@/lib/types";

type Transfer = {
  transfer_id: string;
  status: string;
  item_id: string;
  source_bin_id: string;
  destination_bin_id: string;
};

export default function TransfersPage() {
  const { selectedBinId, sites } = useSelectedBin();
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [transfers, setTransfers] = useState<Transfer[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const bins = sites.flatMap((s) =>
    s.barns.flatMap((b) => b.pens.flatMap((p) => p.bins.map((bin) => ({ ...bin, label: `${s.code}/${b.code}/${p.code}/${bin.code}` })))),
  );

  async function reload() {
    try {
      const [i, t] = await Promise.all([
        apiFetch<{ items: InventoryItem[] }>("items", { searchParams: { limit: "200" } }),
        apiFetch<{ items: Transfer[] }>("transfers", { searchParams: { limit: "50" } }),
      ]);
      setItems(i.items ?? []);
      setTransfers(t.items ?? []);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  useEffect(() => {
    void reload();
  }, []);

  async function initiate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("transfers", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          item_id: String(form.get("item_id")),
          lot_id: String(form.get("lot_id")),
          source_bin_id: String(form.get("source_bin_id") || selectedBinId),
          destination_bin_id: String(form.get("destination_bin_id")),
          quantity: String(form.get("quantity")),
          quantity_uom: String(form.get("quantity_uom")),
          initiated_at: new Date().toISOString(),
        },
      });
      setMessage("Transfer initiated.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function complete(id: string) {
    try {
      await apiFetch(`transfers/${id}/complete`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { completed_at: new Date().toISOString() },
      });
      setMessage("Transfer completed (paired ledger legs).");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function cancel(id: string) {
    try {
      await apiFetch(`transfers/${id}/cancel`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { cancelled_at: new Date().toISOString() },
      });
      setMessage("Transfer cancelled.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <header>
        <h2 className="text-3xl font-semibold">Transfers</h2>
        <p className="text-ink-muted mt-1">
          Completing a transfer writes exactly two opposite ledger legs and relocates the lot.
        </p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="text-sm text-teal-deep">{message}</p> : null}

      <form onSubmit={initiate} className="grid sm:grid-cols-2 gap-3 border border-line bg-surface p-4">
        <select name="item_id" required className="border border-line px-2 py-2">
          <option value="">Item</option>
          {items.map((i) => (
            <option key={i.id} value={i.id}>{i.code}</option>
          ))}
        </select>
        <input name="lot_id" required placeholder="Lot id" className="border border-line px-2 py-2 code text-xs" />
        <select name="source_bin_id" defaultValue={selectedBinId ?? ""} className="border border-line px-2 py-2">
          <option value="">Source bin</option>
          {bins.map((b) => (
            <option key={b.id} value={b.id}>{b.label}</option>
          ))}
        </select>
        <select name="destination_bin_id" required className="border border-line px-2 py-2">
          <option value="">Destination bin</option>
          {bins.map((b) => (
            <option key={b.id} value={b.id}>{b.label}</option>
          ))}
        </select>
        <input name="quantity" required placeholder="Quantity" className="border border-line px-2 py-2" />
        <input name="quantity_uom" required placeholder="UoM" className="border border-line px-2 py-2" />
        <button type="submit" className="sm:col-span-2 bg-teal text-surface-raised py-2">Initiate</button>
      </form>

      <ul className="border border-line bg-surface-raised divide-y divide-line">
        {transfers.map((t) => (
          <li key={t.transfer_id} className="px-4 py-3 flex flex-wrap gap-2 justify-between text-sm">
            <span className="code text-xs">{t.transfer_id.slice(0, 8)} · {t.status}</span>
            {t.status === "initiated" ? (
              <span className="flex gap-3">
                <button
                  type="button"
                  className="underline text-teal"
                  onClick={() => void complete(t.transfer_id)}
                >
                  Complete
                </button>
                <button
                  type="button"
                  className="underline text-block"
                  onClick={() => void cancel(t.transfer_id)}
                >
                  Cancel
                </button>
              </span>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
