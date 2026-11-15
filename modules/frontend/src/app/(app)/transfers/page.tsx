"use client";

import { FormEvent, useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleDisabledNotice } from "@/components/ModuleDisabledNotice";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { optionalIsoDateTime } from "@/lib/optionalIsoDateTime";
import { getInventoryItems } from "@/lib/referenceData";
import type { InventoryItem } from "@/lib/types";

type Transfer = {
  transfer_id: string;
  status: string;
  item_id: string;
  source_bin_id: string;
  destination_bin_id: string;
  outbound_transaction_id: string | null;
  inbound_transaction_id: string | null;
};

export default function TransfersPage() {
  const t = useMessages();
  const c = t.common;
  const tr = t.transfers;
  const { selectedBinId, sites, settings } = useSelectedBin();
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [transfers, setTransfers] = useState<Transfer[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const bins = sites.flatMap((s) =>
    s.barns.flatMap((b) =>
      b.pens.flatMap((p) =>
        p.bins.map((bin) => ({ ...bin, siteId: s.id, label: `${s.name} / ${b.name} / ${p.name} / ${bin.name}` })),
      ),
    ),
  );
  const [seed, setSeed] = useState({ item: "", sourceSite: "", destSite: "" });
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setSeed({
      item: params.get("item_id") ?? "",
      sourceSite: params.get("source_site_id") ?? "",
      destSite: params.get("destination_site_id") ?? "",
    });
  }, []);
  const seedSource = bins.find((bin) => bin.siteId === seed.sourceSite)?.id ?? selectedBinId ?? "";
  const seedDestination = bins.find((bin) => bin.siteId === seed.destSite)?.id ?? "";

  async function reload() {
    try {
      const [i, list] = await Promise.all([
        getInventoryItems(),
        apiFetch<{ items: Transfer[] }>("transfers", { searchParams: { limit: "50" } }),
      ]);
      setItems(i);
      setTransfers(list.items ?? []);
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  useEffect(() => {
    if (!settings.transfers_module_enabled) return;
    void reload();
  }, [settings.transfers_module_enabled]);

  async function initiate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const initiatedAt = optionalIsoDateTime(form.get("initiated_at"));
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
          ...(initiatedAt ? { initiated_at: initiatedAt } : {}),
        },
      });
      setMessage(tr.initiated);
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  async function complete(id: string) {
    try {
      const response = await apiFetch<{
        outbound_transaction_id: string | null;
        inbound_transaction_id: string | null;
      }>(`transfers/${id}/complete`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {},
      });
      if (response.outbound_transaction_id && response.inbound_transaction_id) {
        setMessage(
          tr.completedTxn
            .replace("{outboundId}", response.outbound_transaction_id)
            .replace("{inboundId}", response.inbound_transaction_id),
        );
      } else {
        setMessage(tr.completed);
      }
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
        body: {},
      });
      setMessage(tr.cancelled);
      await reload();
    } catch (err) {
      setError(formatApiError(err));
    }
  }

  if (!settings.transfers_module_enabled) {
    return (
      <div className="max-w-xl">
        <ModuleDisabledNotice guidance={t.admin.transfersModuleDisabled} />
      </div>
    );
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={tr.title} helpSlug="transfers" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{tr.subtitle}</p>
      </header>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <form key={`${seed.item}-${seed.sourceSite}-${seed.destSite}-${items.length}-${bins.length}`} onSubmit={initiate} className="grid sm:grid-cols-2 gap-4 vp-panel">
        <FormField label={c.item} description={c.itemHelp}>
          <select name="item_id" required defaultValue={seed.item} className="w-full border border-line px-2.5 py-2">
            <option value="">{c.item}</option>
            {items.map((i) => (
              <option key={i.id} value={i.id}>{i.name}</option>
            ))}
          </select>
        </FormField>
        <FormField label={tr.lotIdPlaceholder} description={tr.lotIdHelp}>
          <input name="lot_id" required placeholder={tr.lotIdPlaceholder} className="w-full border border-line px-2.5 py-2 code text-xs" />
        </FormField>
        <FormField label={tr.sourceBin} description={tr.sourceBinHelp}>
          <select name="source_bin_id" defaultValue={seedSource} className="w-full border border-line px-2.5 py-2">
            <option value="">{tr.sourceBin}</option>
            {bins.map((b) => (
              <option key={b.id} value={b.id}>{b.label}</option>
            ))}
          </select>
        </FormField>
        <FormField label={tr.destinationBin} description={tr.destinationBinHelp}>
          <select name="destination_bin_id" required defaultValue={seedDestination} className="w-full border border-line px-2.5 py-2">
            <option value="">{tr.destinationBin}</option>
            {bins.map((b) => (
              <option key={b.id} value={b.id}>{b.label}</option>
            ))}
          </select>
        </FormField>
        <FormField label={c.quantity} description={c.quantityHelp}>
          <input name="quantity" required placeholder={c.quantity} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label={c.uom} description={c.uomHelp}>
          <input name="quantity_uom" required placeholder={c.uom} className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <FormField label="Initiated at (optional)" description="Leave blank to use server time (UTC now).">
          <input name="initiated_at" type="datetime-local" className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <button type="submit" className="sm:col-span-2 bg-teal text-surface-raised py-2">{tr.initiate}</button>
      </form>

      <ul className="vp-list divide-y divide-line">
        {transfers.map((transfer) => (
          <li key={transfer.transfer_id} className="px-4 py-3 flex flex-wrap gap-2 justify-between text-sm">
            <span className="code text-xs space-y-1">
              <span className="block">
                {transfer.transfer_id.slice(0, 8)} · {tr.status[transfer.status] ?? transfer.status}
              </span>
              {transfer.outbound_transaction_id ? (
                <span className="block text-ink-muted">
                  {tr.outboundTxnPrefix} {transfer.outbound_transaction_id}
                </span>
              ) : null}
              {transfer.inbound_transaction_id ? (
                <span className="block text-ink-muted">
                  {tr.inboundTxnPrefix} {transfer.inbound_transaction_id}
                </span>
              ) : null}
            </span>
            {transfer.status === "initiated" ? (
              <span className="flex gap-3">
                <button
                  type="button"
                  className="underline text-teal"
                  onClick={() => void complete(transfer.transfer_id)}
                >
                  {tr.complete}
                </button>
                <button
                  type="button"
                  className="underline text-block"
                  onClick={() => void cancel(transfer.transfer_id)}
                >
                  {c.cancel}
                </button>
              </span>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
