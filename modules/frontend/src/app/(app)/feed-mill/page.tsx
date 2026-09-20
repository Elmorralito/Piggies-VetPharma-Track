"use client";

import { FormEvent, useEffect, useState } from "react";

import { ErrorPanel } from "@/components/ErrorPanel";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import type { InventoryItem } from "@/lib/types";

type Ration = {
  id: string;
  name: string;
  version: number;
  target_stage: string;
  lines?: Array<{ item_id: string; pct_inclusion: string }>;
};

type Batch = {
  id: string;
  ration_id: string;
  lot_code: string;
  quantity: string;
  quantity_uom: string;
};

export default function FeedMillPage() {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [rations, setRations] = useState<Ration[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function reload() {
    try {
      const [i, r, b] = await Promise.all([
        apiFetch<{ items: InventoryItem[] }>("items", { searchParams: { limit: "200" } }),
        apiFetch<{ items: Ration[] }>("feed-mill/rations", { searchParams: { limit: "50" } }),
        apiFetch<{ items: Batch[] }>("feed-mill/batches", { searchParams: { limit: "50" } }),
      ]);
      setItems((i.items ?? []).filter((x) => x.item_class === "feed_ingredient"));
      const details = await Promise.all(
        (r.items ?? []).map((summary) =>
          apiFetch<Ration>(`feed-mill/rations/${summary.id}`),
        ),
      );
      setRations(details);
      setBatches(b.items ?? []);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  useEffect(() => {
    void reload();
  }, []);

  async function createRation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const pct = String(form.get("pct_inclusion"));
    try {
      await apiFetch("feed-mill/rations", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          name: String(form.get("name")),
          version: Number(form.get("version") || 1),
          target_stage: String(form.get("target_stage")),
          lines: [
            {
              item_id: String(form.get("item_id")),
              pct_inclusion: pct,
            },
          ],
        },
      });
      setMessage("Ration version created. Inclusion lines must total 100.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function createBatch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("feed-mill/batches", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          ration_id: String(form.get("ration_id")),
          lot_code: String(form.get("lot_code")),
          quantity: String(form.get("quantity")),
          quantity_uom: String(form.get("quantity_uom")),
          produced_at: new Date().toISOString(),
        },
      });
      setMessage("Mill batch recorded. This is not barn inventory until received/transferred.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <header>
        <h2 className="text-3xl font-semibold">Feed mill</h2>
        <p className="text-ink-muted mt-1 border-l-4 border-warn pl-3">
          Mill production is not barn stock. A feed batch has no bin balance until a later ledger receipt or transfer.
        </p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="text-sm text-teal-deep">{message}</p> : null}

      <form onSubmit={createRation} className="grid sm:grid-cols-2 gap-3 border border-line bg-surface p-4">
        <p className="sm:col-span-2 font-medium">Create ration version</p>
        <input name="name" required placeholder="Name" className="border border-line px-2 py-2" />
        <input name="version" type="number" min={1} defaultValue={1} className="border border-line px-2 py-2" />
        <input name="target_stage" required placeholder="Target stage" className="border border-line px-2 py-2" />
        <select name="item_id" required className="border border-line px-2 py-2">
          <option value="">Feed ingredient</option>
          {items.map((i) => (
            <option key={i.id} value={i.id}>{i.code}</option>
          ))}
        </select>
        <input name="pct_inclusion" required defaultValue="100" placeholder="% inclusion" className="border border-line px-2 py-2" />
        <button type="submit" className="bg-teal text-surface-raised">Create ration</button>
      </form>

      <form onSubmit={createBatch} className="grid sm:grid-cols-2 gap-3 border border-line bg-surface p-4">
        <p className="sm:col-span-2 font-medium">Record mill batch</p>
        <select name="ration_id" required className="border border-line px-2 py-2">
          <option value="">Ration</option>
          {rations.map((r) => (
            <option key={r.id} value={r.id}>{r.name} v{r.version}</option>
          ))}
        </select>
        <input name="lot_code" required placeholder="Mill lot code" className="border border-line px-2 py-2 code" />
        <input name="quantity" required placeholder="Quantity" className="border border-line px-2 py-2" />
        <input name="quantity_uom" required placeholder="UoM" className="border border-line px-2 py-2" />
        <button type="submit" className="sm:col-span-2 bg-teal text-surface-raised py-2">Record batch</button>
      </form>

      <div className="grid sm:grid-cols-2 gap-4">
        <div className="border border-line bg-surface-raised p-4">
          <p className="font-medium mb-2">Rations</p>
          <ul className="text-sm space-y-2">
            {rations.map((r) => (
              <li key={r.id} className="space-y-1">
                <p className="code text-xs">
                  {r.name} v{r.version} · {r.target_stage}
                </p>
                <ul className="ml-2 border-l border-line pl-2 text-ink-muted">
                  {(r.lines ?? []).map((line) => (
                    <li key={`${r.id}-${line.item_id}`} className="code text-xs">
                      {items.find((i) => i.id === line.item_id)?.code ?? line.item_id.slice(0, 8)} ·{" "}
                      {line.pct_inclusion}%
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </div>
        <div className="border border-line bg-surface-raised p-4">
          <p className="font-medium mb-2">Batches</p>
          <ul className="text-sm space-y-1">
            {batches.map((b) => (
              <li key={b.id} className="code text-xs">{b.lot_code} · {b.quantity} {b.quantity_uom}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
