"use client";


import { Select } from "@/components/Select";
import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleDisabledNotice } from "@/components/ModuleDisabledNotice";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { ApiClientError } from "@/lib/errors";
import { apiFetch, formatApiError } from "@/lib/api";
import { getInventoryItems } from "@/lib/referenceData";
import type { InventoryItem } from "@/lib/types";

const EMPTY_ITEMS: InventoryItem[] = [];
const EMPTY_POLICIES: StockPolicy[] = [];
const EMPTY_REQUESTS: Request[] = [];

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

type PrioritizedDraftItem = {
  request_id: string;
  item_id: string;
  bin_id: string;
  urgency_score: string;
  recommended_disposition: string;
  disposition_confidence: string;
  peer_excess_available: boolean;
};

type AiPrioritizeResponse = {
  source: string;
  degraded: boolean;
  drafts_evaluated: number;
  items: PrioritizedDraftItem[];
};

export default function ReplenishmentPage() {
  const t = useMessages();
  const c = t.common;
  const r = t.replenishment;
  const { auth, selectedBinId, settings } = useSelectedBin();
  const queryClient = useQueryClient();
  const queryKeys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const replenishmentResource = useMemo(() => queryKeys.resource("replenishment"), [queryKeys]);
  const [actionError, setActionError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [seedItem, setSeedItem] = useState("");
  const [aiPriorities, setAiPriorities] = useState<Record<string, PrioritizedDraftItem>>({});
  const [aiDegraded, setAiDegraded] = useState(false);
  useEffect(() => {
    setSeedItem(new URLSearchParams(window.location.search).get("item_id") ?? "");
  }, []);

  const replenishmentQuery = useQuery({
    queryKey: useMemo(() => replenishmentResource.list(), [replenishmentResource]),
    enabled: settings.replenishment_module_enabled,
    queryFn: async () => {
      const [i, p, req] = await Promise.all([
        getInventoryItems(),
        apiFetch<{ items: StockPolicy[] }>("replenishment/policies"),
        apiFetch<{ items: Request[] }>("replenishment/requests", { searchParams: { limit: "50" } }),
      ]);
      return { items: i, policies: p.items ?? [], requests: req.items ?? [] };
    },
  });

  const items = replenishmentQuery.data?.items ?? EMPTY_ITEMS;
  const policies = replenishmentQuery.data?.policies ?? EMPTY_POLICIES;
  const requests = replenishmentQuery.data?.requests ?? EMPTY_REQUESTS;
  const error =
    actionError ?? (replenishmentQuery.error ? formatApiError(replenishmentQuery.error) : null);

  const upsertPolicyMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, unknown>, unknown>((body, idempotencyKey) =>
      apiFetch("replenishment/policies", { method: "PUT", idempotencyKey, body }),
    ),
    onSuccess: () => {
      setActionError(null);
      setMessage(r.policySaved);
      void queryClient.invalidateQueries({ queryKey: replenishmentResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  const evaluateMutation = useMutation({
    mutationFn: idempotentMutation<void, EvaluateResult>((_, idempotencyKey) =>
      apiFetch<EvaluateResult>("replenishment/evaluate", {
        method: "POST",
        idempotencyKey,
        body: {},
      }),
    ),
    onSuccess: (result) => {
      setActionError(null);
      setMessage(
        r.evaluateResult
          .replace("{evaluated}", String(result.policies_evaluated))
          .replace("{created}", String(result.drafts_created.length))
          .replace("{skipped}", String(result.drafts_skipped_duplicate)),
      );
      void queryClient.invalidateQueries({ queryKey: replenishmentResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  const decideMutation = useMutation({
    mutationFn: idempotentMutation<
      { id: string; version: number; action: "approve" | "reject" },
      unknown
    >(({ id, version, action }, idempotencyKey) =>
      apiFetch(`replenishment/requests/${id}/${action}`, {
        method: "POST",
        idempotencyKey,
        body: { expected_version: version },
      }),
    ),
    onSuccess: (_, { action }) => {
      setActionError(null);
      setMessage(action === "approve" ? r.requestApproved : r.requestRejected);
      void queryClient.invalidateQueries({ queryKey: replenishmentResource.all });
    },
    onError: (err) => {
      setActionError(formatApiError(err));
      if (err instanceof ApiClientError && err.errorCode === "STALE_VERSION") {
        void queryClient.invalidateQueries({ queryKey: replenishmentResource.all });
      }
    },
  });

  const dispatchMutation = useMutation({
    mutationFn: idempotentMutation<string, unknown>((id, idempotencyKey) =>
      apiFetch(`replenishment/requests/${id}/dispatch`, {
        method: "POST",
        idempotencyKey,
        body: {},
      }),
    ),
    onSuccess: () => {
      setActionError(null);
      setMessage(r.dispatched);
      void queryClient.invalidateQueries({ queryKey: replenishmentResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  const aiPrioritizeMutation = useMutation({
    mutationFn: idempotentMutation<void, AiPrioritizeResponse>((_, idempotencyKey) =>
      apiFetch<AiPrioritizeResponse>("replenishment/requests/ai-prioritize", {
        method: "POST",
        idempotencyKey,
        body: { limit: 20 },
      }),
    ),
    onSuccess: (res) => {
      setActionError(null);
      const mapped: Record<string, PrioritizedDraftItem> = {};
      for (const item of res.items) mapped[item.request_id] = item;
      setAiPriorities(mapped);
      setAiDegraded(res.degraded);
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  function upsertPolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedBinId) {
      setActionError({ title: c.binRequiredTitle, guidance: r.binRequiredGuidance });
      return;
    }
    const form = new FormData(event.currentTarget);
    upsertPolicyMutation.mutate({
      item_id: String(form.get("item_id")),
      bin_id: selectedBinId,
      average_daily_demand: String(form.get("average_daily_demand")),
      lead_time_days: Number(form.get("lead_time_days")),
      safety_stock: String(form.get("safety_stock")),
      quantity_uom: String(form.get("quantity_uom")),
      is_active: true,
    });
  }

  function evaluatePolicies() {
    setActionError(null);
    evaluateMutation.mutate(undefined);
  }

  function decide(id: string, version: number, action: "approve" | "reject") {
    decideMutation.mutate({ id, version, action });
  }

  function dispatch(id: string) {
    dispatchMutation.mutate(id);
  }

  if (!settings.replenishment_module_enabled) {
    return (
      <div className="max-w-xl">
        <ModuleDisabledNotice guidance={t.admin.replenishmentModuleDisabled} />
      </div>
    );
  }

  function prioritizeDraftsAi() {
    setActionError(null);
    aiPrioritizeMutation.mutate(undefined);
  }

  const aiLoading = aiPrioritizeMutation.isPending;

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
          <Select
            name="item_id"
            required
            defaultValue={seedItem}
            className="w-full border border-line px-2.5 py-2"
          >
            <option value="">{c.item}</option>
            {items.map((i) => (
              <option key={i.id} value={i.id}>{i.name}</option>
            ))}
          </Select>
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
        <button
          type="submit"
          disabled={upsertPolicyMutation.isPending}
          className="vp-btn-primary disabled:opacity-50"
        >
          {r.savePolicy}
        </button>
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
        <div className="flex flex-wrap items-center gap-2">
          {requests.some((req) => req.status === "draft") ? (
            <button
              type="button"
              disabled={aiLoading}
              className="border border-teal/60 bg-teal-soft/40 px-3 py-2 text-sm font-medium text-teal-deep disabled:opacity-50"
              onClick={() => void prioritizeDraftsAi()}
            >
              {aiLoading ? r.prioritizingDraftsAi : r.prioritizeDraftsAi}
            </button>
          ) : null}
          <button
            type="button"
            disabled={evaluateMutation.isPending}
            className="vp-btn-primary px-4 py-2 disabled:opacity-50"
            onClick={() => evaluatePolicies()}
          >
            {r.evaluatePolicies}
          </button>
        </div>
      </div>

      {aiDegraded && Object.keys(aiPriorities).length > 0 ? (
        <p className="text-xs text-ink-muted border border-line px-3 py-1.5 w-fit">
          {r.aiPrioritizeFallbackBadge}
        </p>
      ) : null}

      <ul className="vp-list divide-y divide-line">
        {requests.length === 0 ? (
          <li className="px-4 py-6 text-sm text-ink-muted">{r.noRequests}</li>
        ) : (
          requests.map((req) => {
            const aiHint = aiPriorities[req.request_id];
            return (
              <li key={req.request_id} className="px-4 py-3 text-sm space-y-2">
                <div className="flex flex-wrap justify-between gap-3">
                  <span className="code text-xs">
                    {req.request_id.slice(0, 8)} · {r.status[req.status] ?? req.status} · v{req.version}
                  </span>
                  <div className="flex flex-wrap items-center gap-2">
                    {aiHint ? (
                      <span className="border border-teal/50 bg-teal-soft/40 px-2 py-0.5 text-xs font-medium text-teal-deep">
                        {r.aiUrgencyLabel.replace("{pct}", String(Math.round(Number(aiHint.urgency_score) * 100)))} ·{" "}
                        {aiHint.recommended_disposition.replace(/_/g, " ")}
                      </span>
                    ) : null}
                    <span>
                      {r.suggestPrefix} {req.suggested_qty}
                    </span>
                  </div>
                </div>
                {aiHint && aiHint.recommended_disposition === "transfer_from_excess_site" ? (
                  <div>
                    <Link href={`/transfers?item_id=${req.item_id}`} className="text-xs underline text-teal">
                      {r.aiTransferLink}
                    </Link>
                  </div>
                ) : null}
                {req.status === "draft" ? (
                <div className="flex gap-3">
                  <button
                    type="button"
                    disabled={decideMutation.isPending}
                    className="underline text-teal disabled:opacity-50"
                    onClick={() => decide(req.request_id, req.version, "approve")}
                  >
                    {r.approve}
                  </button>
                  <button
                    type="button"
                    disabled={decideMutation.isPending}
                    className="underline text-block disabled:opacity-50"
                    onClick={() => decide(req.request_id, req.version, "reject")}
                  >
                    {r.reject}
                  </button>
                </div>
              ) : null}
              {req.status === "approved" ? (
                <button
                  type="button"
                  disabled={dispatchMutation.isPending}
                  className="underline text-teal disabled:opacity-50"
                  onClick={() => dispatch(req.request_id)}
                >
                  {r.dispatch}
                </button>
              ) : null}
            </li>
            );
          })
        )}
      </ul>
    </div>
  );
}
