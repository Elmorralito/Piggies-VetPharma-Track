"use client";

import { FormEvent, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleDisabledNotice } from "@/components/ModuleDisabledNotice";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { ApiClientError } from "@/lib/errors";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { getInventoryItems } from "@/lib/referenceData";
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
  const t = useMessages();
  const c = t.common;
  const r = t.replenishment;
  const { selectedBinId, settings } = useSelectedBin();
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [policies, setPolicies] = useState<StockPolicy[]>([]);
  const [requests, setRequests] = useState<Request[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [seedItem, setSeedItem] = useState("");
  useEffect(() => {
    setSeedItem(new URLSearchParams(window.location.search).get("item_id") ?? "");
  }, []);

  async function reload() {
    try {
      const [i, p, req] = await Promise.all([
        getInventoryItems(),
        apiFetch<{ items: StockPolicy[] }>("replenishment/policies"),
        apiFetch<{ items: Request[] }>("replenishment/requests", { searchParams: { limit: "50" } }),
      ]);
      setItems(i);
      setPolicies(p.items ?? []);
      setRequests(req.items ?? []);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  useEffect(() => {
    if (!settings.replenishment_module_enabled) return;
    void reload();
  }, [settings.replenishment_module_enabled]);

  async function upsertPolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedBinId) {
      setError({ title: c.binRequiredTitle, guidance: r.binRequiredGuidance });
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
      setMessage(r.policySaved);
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
        body: {},
      });
      setMessage(
        r.evaluateResult
          .replace("{evaluated}", String(result.policies_evaluated))
          .replace("{created}", String(result.drafts_created.length))
          .replace("{skipped}", String(result.drafts_skipped_duplicate)),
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
        },
      });
      setMessage(action === "approve" ? r.requestApproved : r.requestRejected);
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
        body: {},
      });
      setMessage(r.dispatched);
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  if (!settings.replenishment_module_enabled) {
    return (
      <div className="max-w-xl">
        <ModuleDisabledNotice guidance={t.admin.replenishmentModuleDisabled} />
      </div>
    );
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={r.title} helpSlug="replenishment" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{r.subtitle}</p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <form key={`${seedItem}-${items.length}`} onSubmit={upsertPolicy} className="grid sm:grid-cols-2 gap-4 vp-panel">
        <p className="sm:col-span-2 font-medium">{r.stockPolicyTitle}</p>
        <FormField label={c.item} description={c.itemHelp}>
          <select
            name="item_id"
            required
            defaultValue={seedItem}
            className="w-full border border-line px-2.5 py-2"
          >
            <option value="">{c.item}</option>
            {items.map((i) => (
              <option key={i.id} value={i.id}>{i.name}</option>
            ))}
          </select>
        </FormField>
        <FormField label={c.uom} description={c.uomHelp}>
          <input name="quantity_uom" required placeholder={c.uom} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={r.avgDailyDemand} description={r.avgDailyDemandHelp}>
          <input name="average_daily_demand" required placeholder={r.avgDailyDemand} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={r.leadTimeDays} description={r.leadTimeDaysHelp}>
          <input name="lead_time_days" required type="number" min={0} placeholder={r.leadTimeDays} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={r.safetyStock} description={r.safetyStockHelp}>
          <input name="safety_stock" required placeholder={r.safetyStock} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <button type="submit" className="bg-teal text-surface-raised">{r.savePolicy}</button>
      </form>

      <div className="vp-list">
        <p className="px-4 py-3 font-medium border-b border-line">{r.activePolicies}</p>
        <ul className="divide-y divide-line">
          {policies.length === 0 ? (
            <li className="px-4 py-6 text-sm text-ink-muted">{r.noPolicies}</li>
          ) : (
            policies.map((policy) => (
              <li key={policy.policy_id} className="px-4 py-3 text-sm flex flex-wrap gap-3 justify-between">
                <span className="code text-xs">
                  {items.find((i) => i.id === policy.item_id)?.code ?? policy.item_id.slice(0, 8)} @{" "}
                  {policy.bin_id.slice(0, 8)}
                  {!policy.is_active ? ` · ${r.policyInactive}` : ""}
                </span>
                <span className="text-ink-muted">
                  {r.policySummary
                    .replace("{rop}", policy.reorder_point)
                    .replace("{uom}", policy.quantity_uom)
                    .replace("{safety}", policy.safety_stock)
                    .replace("{days}", policy.lead_time_days)}
                </span>
              </li>
            ))
          )}
        </ul>
      </div>

      <div className="vp-panel flex flex-wrap gap-3 items-center justify-between">
        <p className="text-sm text-ink-muted">{r.evaluateHint}</p>
        <button
          type="button"
          className="bg-teal text-surface-raised px-4 py-2"
          onClick={() => void evaluatePolicies()}
        >
          {r.evaluatePolicies}
        </button>
      </div>

      <ul className="vp-list divide-y divide-line">
        {requests.length === 0 ? (
          <li className="px-4 py-6 text-sm text-ink-muted">{r.noRequests}</li>
        ) : (
          requests.map((req) => (
            <li key={req.request_id} className="px-4 py-3 text-sm space-y-2">
              <div className="flex justify-between gap-3">
                <span className="code text-xs">
                  {req.request_id.slice(0, 8)} · {r.status[req.status] ?? req.status} · v{req.version}
                </span>
                <span>
                  {r.suggestPrefix} {req.suggested_qty}
                </span>
              </div>
              {req.status === "draft" ? (
                <div className="flex gap-3">
                  <button
                    type="button"
                    className="underline text-teal"
                    onClick={() => void decide(req.request_id, req.version, "approve")}
                  >
                    {r.approve}
                  </button>
                  <button
                    type="button"
                    className="underline text-block"
                    onClick={() => void decide(req.request_id, req.version, "reject")}
                  >
                    {r.reject}
                  </button>
                </div>
              ) : null}
              {req.status === "approved" ? (
                <button
                  type="button"
                  className="underline text-teal"
                  onClick={() => void dispatch(req.request_id)}
                >
                  {r.dispatch}
                </button>
              ) : null}
            </li>
          ))
        )}
      </ul>
    </div>
  );
}
