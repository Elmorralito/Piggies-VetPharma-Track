"use client";


import { Select } from "@/components/Select";
import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleDisabledNotice } from "@/components/ModuleDisabledNotice";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { optionalIsoDateTime } from "@/lib/optionalIsoDateTime";
import { getInventoryItems } from "@/lib/referenceData";
import type { InventoryItem } from "@/lib/types";

const EMPTY_ITEMS: InventoryItem[] = [];
const EMPTY_RATIONS: Ration[] = [];
const EMPTY_BATCHES: Batch[] = [];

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
  const t = useMessages();
  const c = t.common;
  const fm = t.feedMill;
  const { auth, settings } = useSelectedBin();
  const queryClient = useQueryClient();
  const queryKeys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const feedMillResource = useMemo(() => queryKeys.resource("feed-mill"), [queryKeys]);
  const [actionError, setActionError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const feedMillQuery = useQuery({
    queryKey: useMemo(() => feedMillResource.list(), [feedMillResource]),
    enabled: settings.feed_mill_module_enabled,
    queryFn: async () => {
      const [itemsPage, r, b] = await Promise.all([
        getInventoryItems(),
        apiFetch<{ items: Ration[] }>("feed-mill/rations", { searchParams: { limit: "50" } }),
        apiFetch<{ items: Batch[] }>("feed-mill/batches", { searchParams: { limit: "50" } }),
      ]);
      // List embeds ingredient lines — no per-ration detail fan-out.
      return {
        items: itemsPage.filter((x) => x.item_class === "feed_ingredient"),
        rations: r.items ?? [],
        batches: b.items ?? [],
      };
    },
  });

  const items = feedMillQuery.data?.items ?? EMPTY_ITEMS;
  const rations = feedMillQuery.data?.rations ?? EMPTY_RATIONS;
  const batches = feedMillQuery.data?.batches ?? EMPTY_BATCHES;
  const error =
    actionError ?? (feedMillQuery.error ? formatApiError(feedMillQuery.error) : null);

  const createRationMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, unknown>, unknown>((body, idempotencyKey) =>
      apiFetch("feed-mill/rations", { method: "POST", idempotencyKey, body }),
    ),
    onSuccess: () => {
      setActionError(null);
      setMessage(fm.rationCreated);
      void queryClient.invalidateQueries({ queryKey: feedMillResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  const createBatchMutation = useMutation({
    mutationFn: idempotentMutation<Record<string, unknown>, unknown>((body, idempotencyKey) =>
      apiFetch("feed-mill/batches", { method: "POST", idempotencyKey, body }),
    ),
    onSuccess: () => {
      setActionError(null);
      setMessage(fm.batchRecorded);
      void queryClient.invalidateQueries({ queryKey: feedMillResource.all });
    },
    onError: (err) => setActionError(formatApiError(err)),
  });

  function createRation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const pct = String(form.get("pct_inclusion"));
    createRationMutation.mutate({
      name: String(form.get("name")),
      version: Number(form.get("version") || 1),
      target_stage: String(form.get("target_stage")),
      lines: [
        {
          item_id: String(form.get("item_id")),
          pct_inclusion: pct,
        },
      ],
    });
  }

  function createBatch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const producedAt = optionalIsoDateTime(form.get("produced_at"));
    createBatchMutation.mutate({
      ration_id: String(form.get("ration_id")),
      lot_code: String(form.get("lot_code")),
      quantity: String(form.get("quantity")),
      quantity_uom: String(form.get("quantity_uom")),
      ...(producedAt ? { produced_at: producedAt } : {}),
    });
  }

  if (!settings.feed_mill_module_enabled) {
    return (
      <div className="max-w-xl">
        <ModuleDisabledNotice guidance={t.admin.feedMillModuleDisabled} />
      </div>
    );
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={fm.title} helpSlug="feed-mill" />
        <p className="text-ink-muted mt-1 border-l-4 border-warn pl-3">{fm.subtitle}</p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <form onSubmit={createRation} className="grid sm:grid-cols-2 gap-4 vp-panel">
        <p className="sm:col-span-2 font-medium">{fm.createRationVersion}</p>
        <FormField label={c.name} description={fm.rationNameHelp}>
          <input name="name" required placeholder={c.name} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={fm.version} description={fm.rationVersionHelp}>
          <input name="version" type="number" min={1} defaultValue={1} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={fm.targetStage} description={fm.targetStageHelp}>
          <input name="target_stage" required placeholder={fm.targetStage} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={fm.feedIngredient} description={fm.feedIngredientHelp}>
          <Select name="item_id" required className="w-full border border-line px-2.5 py-2">
            <option value="">{fm.feedIngredient}</option>
            {items.map((i) => (
              <option key={i.id} value={i.id}>{i.name}</option>
            ))}
          </Select>
        </FormField>
        <FormField label={fm.pctInclusion} description={fm.pctInclusionHelp}>
          <input name="pct_inclusion" required defaultValue="100" placeholder={fm.pctInclusion} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <button
          type="submit"
          disabled={createRationMutation.isPending}
          className="vp-btn-primary disabled:opacity-50"
        >
          {fm.createRation}
        </button>
      </form>

      <form onSubmit={createBatch} className="grid sm:grid-cols-2 gap-4 vp-panel">
        <p className="sm:col-span-2 font-medium">{fm.recordBatch}</p>
        <FormField label={fm.rationOption} description={fm.rationSelectHelp}>
          <Select name="ration_id" required className="w-full border border-line px-2.5 py-2">
            <option value="">{fm.rationOption}</option>
            {rations.map((r) => (
              <option key={r.id} value={r.id}>{r.name} v{r.version}</option>
            ))}
          </Select>
        </FormField>
        <FormField label={fm.millLotCode} description={fm.millLotCodeHelp}>
          <input name="lot_code" placeholder={c.lotCodeOptional} className="w-full border border-line px-2 py-2 code" />
        </FormField>
        <FormField label={c.quantity} description={c.quantityHelp}>
          <input name="quantity" required placeholder={c.quantity} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={c.uom} description={c.uomHelp}>
          <input name="quantity_uom" required placeholder={c.uom} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label="Produced at (optional)" description="Leave blank to use server time (UTC now).">
          <input name="produced_at" type="datetime-local" className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <button
          type="submit"
          disabled={createBatchMutation.isPending}
          className="sm:col-span-2 vp-btn-primary py-2 disabled:opacity-50"
        >
          {fm.recordBatchButton}
        </button>
      </form>

      <div className="grid sm:grid-cols-2 gap-4">
        <div className="vp-list p-4">
          <p className="font-medium mb-2">{fm.rationsHeading}</p>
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
        <div className="vp-list p-4">
          <p className="font-medium mb-2">{fm.batchesHeading}</p>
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
