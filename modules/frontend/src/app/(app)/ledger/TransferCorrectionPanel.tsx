"use client";


import { Select } from "@/components/Select";
import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FormEvent, useEffect, useId, useMemo, useRef, useState } from "react";
import Link from "next/link";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleDisabledNotice } from "@/components/ModuleDisabledNotice";
import { apiFetch, formatApiError } from "@/lib/api";
import { optionalIsoDateTime } from "@/lib/optionalIsoDateTime";
import { useMessages } from "@/i18n/LocaleProvider";

type TransferHit = {
  transfer_id: string;
  status: string;
  item_code: string;
  item_name: string;
  quantity: string;
  quantity_uom: string;
  source_bin_code: string;
  destination_bin_id: string;
  destination_bin_code: string;
  outbound_transaction_id: string | null;
  inbound_transaction_id: string | null;
  can_edit_header: boolean;
  can_edit_completed_times: boolean;
  initiated_at?: string | null;
  completed_at: string | null;
  source_lot_on_hand: string | null;
};

function toDatetimeLocalValue(iso: string | null | undefined): string {
  if (!iso) return "";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}T${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`;
}

export default function TransferCorrectionPanel() {
  const t = useMessages();
  const lg = t.ledger;
  const { auth, sites, settings } = useSelectedBin();
  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const listboxId = useId();
  const searchRef = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [result, setResult] = useState<{ correction_id: string; fields_changed: string[] } | null>(null);
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [selected, setSelected] = useState<TransferHit | null>(null);
  const [reason, setReason] = useState("");
  const [destBinId, setDestBinId] = useState("");
  const [initiatedAt, setInitiatedAt] = useState("");
  const [completedAt, setCompletedAt] = useState("");
  const [quantity, setQuantity] = useState("");

  const correctionMutation = useMutation({
    mutationFn: idempotentMutation<
      Record<string, string | null>,
      { correction_id: string; fields_changed: string[] }
    >((body, idempotencyKey) =>
      apiFetch<{ correction_id: string; fields_changed: string[] }>(
        "ledger/transfer-corrections",
        { method: "POST", idempotencyKey, body },
      ),
    ),
    onSuccess: (response) => {
      setError(null);
      setResult(response);
      setSelected(null);
      setQuery("");
      setReason("");
    },
    onError: (err) => setError(formatApiError(err)),
  });
  const submitting = correctionMutation.isPending;

  const canSubmit = Boolean(selected?.can_edit_header || selected?.can_edit_completed_times);

  const bins = sites.flatMap((s) =>
    s.barns.flatMap((b) =>
      b.pens.flatMap((p) =>
        p.bins.map((bin) => ({
          ...bin,
          label: `${s.name} / ${b.name} / ${p.name} / ${bin.code}`,
        })),
      ),
    ),
  );

  useEffect(() => {
    if (!selected) return;
    setDestBinId(selected.destination_bin_id);
    setInitiatedAt(
      selected.can_edit_completed_times ? toDatetimeLocalValue(selected.initiated_at) : "",
    );
    setCompletedAt(toDatetimeLocalValue(selected.completed_at));
    setQuantity(selected.quantity);
  }, [selected]);

  useEffect(() => {
    const handle = window.setTimeout(() => setDebouncedQuery(query.trim()), 280);
    return () => window.clearTimeout(handle);
  }, [query]);

  const skipTransferSearch = Boolean(selected && debouncedQuery === selected.transfer_id);
  const transferSearchQuery = useQuery({
    queryKey: [...keys.resource("ledger-transfers").list(), debouncedQuery],
    enabled: debouncedQuery.length >= 2 && !skipTransferSearch,
    queryFn: ({ signal }) =>
      apiFetch<{ items: TransferHit[] }>("ledger/transfers", {
        searchParams: { q: debouncedQuery, limit: "20" },
        signal,
      }),
  });
  const hits =
    selected || debouncedQuery.length < 2 || skipTransferSearch
      ? []
      : (transferSearchQuery.data?.items ?? []);
  const searching = transferSearchQuery.isFetching;
  useEffect(() => {
    if (!transferSearchQuery.error) return;
    setError(formatApiError(transferSearchQuery.error));
  }, [transferSearchQuery.error]);
  useEffect(() => {
    if (transferSearchQuery.isSuccess) setError(null);
  }, [transferSearchQuery.isSuccess, transferSearchQuery.dataUpdatedAt]);

  if (!settings.transfers_module_enabled) {
    return (
      <ModuleDisabledNotice guidance={t.admin.transfersModuleDisabled} />
    );
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !canSubmit) {
      setError({ title: lg.transferCompletedTitle, guidance: lg.transferCompletedGuidance });
      return;
    }
    if (reason.trim().length < 3) {
      setError({ title: lg.poReasonRequiredTitle, guidance: lg.poReasonRequiredGuidance });
      return;
    }
    const body: Record<string, string | null> = {
      transfer_id: selected.transfer_id,
      reason: reason.trim(),
    };
    if (selected.can_edit_header) {
      if (destBinId && destBinId !== selected.destination_bin_id) {
        body.destination_bin_id = destBinId;
      }
      if (quantity.trim() && quantity.trim() !== selected.quantity) {
        body.quantity = quantity.trim();
      }
    }
    if (selected.can_edit_header) {
      const initiated = optionalIsoDateTime(initiatedAt);
      if (initiated) body.initiated_at = initiated;
    }
    if (selected.can_edit_completed_times) {
      const initiated = optionalIsoDateTime(initiatedAt);
      const originalInitiated = selected.initiated_at
        ? new Date(selected.initiated_at).toISOString()
        : null;
      if (initiated && initiated !== originalInitiated) {
        body.initiated_at = initiated;
      }
      const completed = optionalIsoDateTime(completedAt);
      const originalCompleted = selected.completed_at
        ? new Date(selected.completed_at).toISOString()
        : null;
      if (completed && completed !== originalCompleted) {
        body.completed_at = completed;
      }
    }
    if (Object.keys(body).length <= 2) {
      setError({ title: lg.poNoChangesTitle, guidance: lg.transferNoChangesGuidance });
      return;
    }
    correctionMutation.mutate(body);
  }

  return (
    <form onSubmit={submit} className="grid gap-4 vp-panel">
      <div>
        <p className="font-medium">{lg.transferFormTitle}</p>
        <p className="text-sm text-ink-muted mt-1">{lg.transferFormHint}</p>
      </div>
      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {result ? (
        <div className="vp-list px-4 py-3 text-sm">
          <p className="font-medium text-teal-deep">{lg.transferCorrectionPosted}</p>
          <p className="code text-xs">{result.correction_id}</p>
        </div>
      ) : null}
      <FormField label={lg.transferSearchLabel} description={lg.transferSearchHelp}>
        <div className="relative">
          <input
            ref={searchRef}
            type="search"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelected(null);
            }}
            placeholder={lg.transferSearchPlaceholder}
            className="w-full border border-line px-2.5 py-2"
          />
          {searching ? <p className="text-xs text-ink-muted mt-1">{lg.searching}</p> : null}
          {hits.length > 0 ? (
            <ul
              id={listboxId}
              className="absolute z-20 mt-1 max-h-72 w-full overflow-auto border border-line bg-surface-raised"
            >
              {hits.map((hit) => (
                <li key={hit.transfer_id}>
                  <button
                    type="button"
                    className="w-full text-left px-3 py-2 text-sm hover:bg-teal-soft/60"
                    onClick={() => {
                      setSelected(hit);
                      setQuery(hit.transfer_id.slice(0, 8) + "…");
                    }}
                  >
                    <span className="font-medium">
                      {hit.item_code} — {hit.item_name}
                    </span>
                    <span className="block text-xs text-ink-muted">
                      {hit.status} · {hit.source_bin_code} → {hit.destination_bin_code}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </FormField>
      {selected ? (
        <div className="space-y-3 rounded border border-teal/30 bg-teal-soft/20 px-3 py-3 text-sm">
          <p className="font-medium">{lg.transferSelectedTitle}</p>
          {selected.can_edit_completed_times && selected.outbound_transaction_id ? (
            <p className="text-ink-muted text-xs leading-relaxed">
              {lg.transferCompletedTimesHint}{" "}
              <Link
                href={`/ledger?txn=${encodeURIComponent(selected.outbound_transaction_id)}`}
                className="underline text-teal-deep"
              >
                {lg.transferOutboundLink}
              </Link>
              {selected.inbound_transaction_id ? (
                <>
                  {" · "}
                  <Link
                    href={`/ledger?txn=${encodeURIComponent(selected.inbound_transaction_id)}`}
                    className="underline text-teal-deep"
                  >
                    {lg.transferInboundLink}
                  </Link>
                </>
              ) : null}
            </p>
          ) : null}
          {selected.can_edit_header ? (
            <>
              <FormField label={lg.transferDestBin}>
                <Select
                  value={destBinId}
                  onChange={(e) => setDestBinId(e.target.value)}
                  className="w-full border border-line px-2 py-1.5"
                >
                  {bins.map((bin) => (
                    <option key={bin.id} value={bin.id}>
                      {bin.label}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField
                label={lg.transferQuantity}
                description={
                  selected.source_lot_on_hand != null
                    ? `${lg.transferQuantityHelp} ${selected.source_lot_on_hand} ${selected.quantity_uom}`
                    : lg.transferQuantityHelp
                }
              >
                <div className="flex flex-wrap gap-2 items-center">
                  <input
                    value={quantity}
                    onChange={(e) => setQuantity(e.target.value)}
                    className="flex-1 min-w-[8rem] border border-line px-2 py-1.5 font-mono text-sm"
                    inputMode="decimal"
                  />
                  {selected.source_lot_on_hand != null ? (
                    <button
                      type="button"
                      className="text-xs underline text-teal-deep"
                      onClick={() => setQuantity(String(selected.source_lot_on_hand))}
                    >
                      {lg.transferUseOnHand}
                    </button>
                  ) : null}
                </div>
              </FormField>
            </>
          ) : null}
          {canSubmit ? (
            <>
              <FormField label={lg.transferInitiatedAt}>
                <input
                  type="datetime-local"
                  value={initiatedAt}
                  onChange={(e) => setInitiatedAt(e.target.value)}
                  className="w-full border border-line px-2 py-1.5"
                />
              </FormField>
              {selected.can_edit_completed_times ? (
                <FormField label={lg.transferCompletedAt}>
                  <input
                    type="datetime-local"
                    value={completedAt}
                    onChange={(e) => setCompletedAt(e.target.value)}
                    className="w-full border border-line px-2 py-1.5"
                  />
                </FormField>
              ) : null}
              <FormField label={lg.poReasonLabel}>
                <textarea
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  rows={2}
                  className="w-full border border-line px-2 py-1.5"
                  required
                  minLength={3}
                />
              </FormField>
            </>
          ) : null}
        </div>
      ) : null}
      <button
        type="submit"
        disabled={!canSubmit || submitting}
        className="vp-btn-primary px-4 py-2 justify-self-start disabled:opacity-40"
      >
        {submitting ? lg.poPostWorking : lg.transferPostCorrection}
      </button>
    </form>
  );
}
