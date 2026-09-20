"use client";

import { FormEvent, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ApiClientError } from "@/lib/errors";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import type { InventoryItem } from "@/lib/types";

type Request = {
  request_id: string;
  status: string;
  version: number;
  item_id: string;
  bin_id: string;
  suggested_qty: string;
};

type StockPolicy = {
  policy_id: string;
  item_id: string;
  bin_id: string;
  average_daily_demand: string;
  lead_time_days: string;
  safety_stock: string;
  quantity_uom: string;
  is_active: boolean;
  reorder_point: string;
};

type EvaluateResult = {
  policies_evaluated: number;
  drafts_skipped_duplicate: number;
  drafts_created: Array<{ request_id: string }>;
};

export default function ReplenishmentPage() {
  const { selectedBinId } = useSelectedBin();
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [policies, setPolicies] = useState<StockPolicy[]>([]);
  const [requests, setRequests] = useState<Request[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function reload() {
    try {
      const [i, p, r] = await Promise.all([
        apiFetch<{ items: InventoryItem[] }>("items", { searchParams: { limit: "200" } }),
        apiFetch<{ items: StockPolicy[] }>("replenishment/policies"),
        apiFetch<{ items: Request[] }>("replenishment/requests", { searchParams: { limit: "50" } }),
      ]);
      setItems(i.items ?? []);
      setPolicies(p.items ?? []);
      setRequests(r.items ?? []);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  useEffect(() => {
    void reload();
  }, []);

  async function upsertPolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedBinId) {
      setError({ title: "Bin required", guidance: "Select a bin for the stock policy." });
      return;
    }
    const form = new FormData(event.currentTarget);
    try {
      await apiFetch("replenishment/policies", {
        method: "PUT",
        idempotencyKey: newIdempotencyKey(),
        body: {
          item_id: String(form.get("item_id")),
          bin_id: selectedBinId,
          average_daily_demand: String(form.get("average_daily_demand")),
          lead_time_days: Number(form.get("lead_time_days")),
          safety_stock: String(form.get("safety_stock")),
          quantity_uom: String(form.get("quantity_uom")),
          is_active: true,
        },
      });
      setMessage("Policy saved. Reorder point is derived — not manually editable.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function evaluatePolicies() {
    setError(null);
    try {
      const result = await apiFetch<EvaluateResult>("replenishment/evaluate", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { started_at: new Date().toISOString() },
      });
      setMessage(
        `Evaluated ${result.policies_evaluated} policies · created ${result.drafts_created.length} drafts · skipped ${result.drafts_skipped_duplicate} duplicates. Drafts are not auto-approved.`,
      );
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function decide(id: string, version: number, action: "approve" | "reject") {
    try {
      await apiFetch(`replenishment/requests/${id}/${action}`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          expected_version: version,
          decided_at: new Date().toISOString(),
        },
      });
      setMessage(`Request ${action}d.`);
      await reload();
    } catch (err) {
      if (err instanceof ApiClientError && err.errorCode === "STALE_VERSION") {
        setError(formatApiError(err));
        await reload();
        return;
      }
      setError(formatApiError(err));
    }
  }

  async function dispatch(id: string) {
    try {
      await apiFetch(`replenishment/requests/${id}/dispatch`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: { dispatched_at: new Date().toISOString() },
      });
      setMessage("Dispatched.");
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <header>
        <h2 className="text-3xl font-semibold">Replenishment</h2>
        <p className="text-ink-muted mt-1">
          Drafts never auto-approve. Approvals use optimistic versioning; dispatch requires approval.
        </p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="text-sm text-teal-deep">{message}</p> : null}

      <form onSubmit={upsertPolicy} className="grid sm:grid-cols-2 gap-3 border border-line bg-surface p-4">
        <p className="sm:col-span-2 font-medium">Stock policy (derived reorder point)</p>
        <select name="item_id" required className="border border-line px-2 py-2">
          <option value="">Item</option>
          {items.map((i) => (
            <option key={i.id} value={i.id}>{i.code}</option>
          ))}
        </select>
        <input name="quantity_uom" required placeholder="UoM" className="border border-line px-2 py-2" />
        <input name="average_daily_demand" required placeholder="Avg daily demand" className="border border-line px-2 py-2" />
        <input name="lead_time_days" required type="number" min={0} placeholder="Lead time days" className="border border-line px-2 py-2" />
        <input name="safety_stock" required placeholder="Safety stock" className="border border-line px-2 py-2" />
        <button type="submit" className="bg-teal text-surface-raised">Save policy</button>
      </form>

      <div className="border border-line bg-surface-raised">
        <p className="px-4 py-3 font-medium border-b border-line">Active policies</p>
        <ul className="divide-y divide-line">
          {policies.length === 0 ? (
            <li className="px-4 py-6 text-sm text-ink-muted">No stock policies yet.</li>
          ) : (
            policies.map((policy) => (
              <li key={policy.policy_id} className="px-4 py-3 text-sm flex flex-wrap gap-3 justify-between">
                <span className="code text-xs">
                  {items.find((i) => i.id === policy.item_id)?.code ?? policy.item_id.slice(0, 8)} @{" "}
                  {policy.bin_id.slice(0, 8)}
                  {!policy.is_active ? " · inactive" : ""}
                </span>
                <span className="text-ink-muted">
                  ROP {policy.reorder_point} {policy.quantity_uom} · safety {policy.safety_stock} · LT{" "}
                  {policy.lead_time_days}d
                </span>
              </li>
            ))
          )}
        </ul>
      </div>

      <div className="border border-line bg-surface p-4 flex flex-wrap gap-3 items-center justify-between">
        <p className="text-sm text-ink-muted">
          Run evaluation to create draft requests for breached policies.
        </p>
        <button
          type="button"
          className="bg-teal text-surface-raised px-4 py-2"
          onClick={() => void evaluatePolicies()}
        >
          Evaluate policies
        </button>
      </div>

      <ul className="border border-line bg-surface-raised divide-y divide-line">
        {requests.length === 0 ? (
          <li className="px-4 py-6 text-sm text-ink-muted">No replenishment requests yet.</li>
        ) : (
          requests.map((r) => (
            <li key={r.request_id} className="px-4 py-3 text-sm space-y-2">
              <div className="flex justify-between gap-3">
                <span className="code text-xs">
                  {r.request_id.slice(0, 8)} · {r.status} · v{r.version}
                </span>
                <span>Suggest {r.suggested_qty}</span>
              </div>
              {r.status === "draft" ? (
                <div className="flex gap-3">
                  <button
                    type="button"
                    className="underline text-teal"
                    onClick={() => void decide(r.request_id, r.version, "approve")}
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    className="underline text-block"
                    onClick={() => void decide(r.request_id, r.version, "reject")}
                  >
                    Reject
                  </button>
                </div>
              ) : null}
              {r.status === "approved" ? (
                <button
                  type="button"
                  className="underline text-teal"
                  onClick={() => void dispatch(r.request_id)}
                >
                  Dispatch
                </button>
              ) : null}
            </li>
          ))
        )}
      </ul>
    </div>
  );
}
