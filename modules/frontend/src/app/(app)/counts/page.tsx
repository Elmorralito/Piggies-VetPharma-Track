"use client";

import { FormEvent, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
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

function hasAdjustableVariance(line: CountLine): boolean {
  if (line.adjustment_transaction_id) return false;
  if (line.variance == null || line.variance === "") return false;
  const value = Number(line.variance);
  return Number.isFinite(value) && value !== 0;
}

export default function CountsPage() {
  const { selectedBinId, auth } = useSelectedBin();
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [counts, setCounts] = useState<Count[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function reload() {
    try {
      const [i, c] = await Promise.all([
        apiFetch<{ items: InventoryItem[] }>("items", { searchParams: { limit: "200" } }),
        apiFetch<{ items: Count[] }>("counts", { searchParams: { limit: "50" } }),
      ]);
      setItems(i.items ?? []);
      // List payloads omit lines; hydrate each count for variance/adjust UI.
      const details = await Promise.all(
        (c.items ?? []).map((summary) =>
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

  async function openCount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedBinId) {
      setError({ title: "Bin required", guidance: "Select a bin before opening a count." });
      return;
    }
    const form = new FormData(event.currentTarget);
    try {
      const opened = await apiFetch<{ count_id: string }>("counts", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          bin_id: selectedBinId,
          opened_at: new Date().toISOString(),
        },
      });
      const countId = opened.count_id;
      await apiFetch(`counts/${countId}/lines`, {
        method: "PUT",
        idempotencyKey: newIdempotencyKey(),
        body: {
          item_id: String(form.get("item_id")),
          counted_qty: String(form.get("counted_quantity")),
          quantity_uom: String(form.get("quantity_uom") || "kg"),
        },
      });
      setMessage("Count opened with line.");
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
        body: { closed_at: new Date().toISOString() },
      });
      setMessage("Count closed (immutable). Adjust non-zero variance lines next.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function adjustLine(countId: string, lineId: string, reasonCode: string) {
    if (!auth.user_id) {
      setError({
        title: "Approver required",
        guidance: "Sign in again so the adjustment can record approved_by_user_id.",
      });
      return;
    }
    try {
      await apiFetch(`counts/${countId}/lines/${lineId}/adjust`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          reason_code: reasonCode || "PHYSICAL_COUNT",
          approved_by_user_id: auth.user_id,
          occurred_at: new Date().toISOString(),
        },
      });
      setMessage("Variance adjustment posted to the ledger.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <header>
        <h2 className="text-3xl font-semibold">Physical counts</h2>
        <p className="text-ink-muted mt-1">
          Variance is derived. Closed counts cannot be edited. Zero-variance adjustments are rejected.
        </p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="text-sm text-teal-deep">{message}</p> : null}

      <form onSubmit={openCount} className="grid sm:grid-cols-3 gap-3 border border-line bg-surface p-4">
        <select name="item_id" required className="border border-line px-2 py-2">
          <option value="">Item</option>
          {items.map((i) => (
            <option key={i.id} value={i.id}>{i.code}</option>
          ))}
        </select>
        <input name="counted_quantity" required placeholder="Counted qty" className="border border-line px-2 py-2" />
        <input name="quantity_uom" required defaultValue="kg" placeholder="UoM" className="border border-line px-2 py-2" />
        <button type="submit" className="bg-teal text-surface-raised">Open count</button>
      </form>

      <ul className="border border-line bg-surface-raised divide-y divide-line">
        {counts.map((c) => (
          <li key={c.count_id} className="px-4 py-3 text-sm space-y-2">
            <div className="flex justify-between text-sm gap-3">
              <span className="code text-xs">{c.count_id.slice(0, 8)} · {c.status}</span>
              {c.status !== "closed" ? (
                <button
                  type="button"
                  className="underline text-teal"
                  onClick={() => void closeCount(c.count_id)}
                >
                  Close
                </button>
              ) : null}
            </div>
            {(c.lines ?? []).length > 0 ? (
              <ul className="ml-2 space-y-2 border-l border-line pl-3">
                {(c.lines ?? []).map((line) => (
                  <li key={line.line_id} className="flex flex-wrap gap-2 justify-between items-center">
                    <span className="code text-xs">
                      {items.find((i) => i.id === line.item_id)?.code ?? line.item_id.slice(0, 8)} ·
                      counted {line.counted_qty}
                      {line.expected_qty != null ? ` · expected ${line.expected_qty}` : ""}
                      {line.variance != null ? ` · var ${line.variance}` : ""} {line.quantity_uom}
                      {line.adjustment_transaction_id ? " · adjusted" : ""}
                    </span>
                    {c.status === "closed" && hasAdjustableVariance(line) ? (
                      <button
                        type="button"
                        className="underline text-teal"
                        onClick={() =>
                          void adjustLine(c.count_id, line.line_id, "PHYSICAL_COUNT")
                        }
                      >
                        Adjust variance
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
