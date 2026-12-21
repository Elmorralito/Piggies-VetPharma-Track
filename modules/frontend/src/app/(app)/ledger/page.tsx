"use client";

import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FormEvent, useEffect, useId, useMemo, useRef, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FocusAlert } from "@/components/FocusAlert";
import { ModuleDisabledNotice } from "@/components/ModuleDisabledNotice";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/formatDate";

import CorrectionAuditPanel from "./CorrectionAuditPanel";
import PurchaseOrderCorrectionPanel from "./PurchaseOrderCorrectionPanel";
import TransferCorrectionPanel from "./TransferCorrectionPanel";

type CorrectionTab = "movements" | "purchase_orders" | "transfers" | "audit";

function resolveCorrectionTab(raw: string | null): CorrectionTab | null {
  if (raw === "purchase_orders" || raw === "pos" || raw === "po") return "purchase_orders";
  if (raw === "transfers" || raw === "transfer") return "transfers";
  if (raw === "audit" || raw === "history") return "audit";
  if (raw === "movements" || raw === "ledger") return "movements";
  return null;
}

type CorrectionResult = {
  correction_transaction_id: string;
  original_transaction_id: string;
  quantity: string;
};

type LedgerSearchHit = {
  transaction_id: string;
  movement_type: string;
  quantity: string;
  quantity_uom: string;
  occurred_at: string;
  item_code: string;
  item_name: string;
  bin_code: string;
  lot_code: string | null;
  actor_email: string | null;
  actor_display_name: string | null;
  already_corrected: boolean;
};

export default function LedgerCorrectionsPage() {
  const t = useMessages();
  const { locale } = useLocale();
  const lg = t.ledger;
  const { auth, settings } = useSelectedBin();
  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const listboxId = useId();
  const searchRef = useRef<HTMLInputElement>(null);
  const correctionMutation = useMutation({
    mutationFn: idempotentMutation<{ original_transaction_id: string }, CorrectionResult>(
      (body, idempotencyKey) =>
        apiFetch<CorrectionResult>("ledger/corrections", { method: "POST", idempotencyKey, body }),
    ),
  });
  // A ref, not state: two submits in one render cycle would each get a fresh key and post twice.
  const submitLock = useRef(false);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [result, setResult] = useState<CorrectionResult | null>(null);
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [selected, setSelected] = useState<LedgerSearchHit | null>(null);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [manualTxnId, setManualTxnId] = useState("");
  const [repointNotice, setRepointNotice] = useState<{
    from: string;
    to: string;
    count: number;
  } | null>(null);
  const [correctionTab, setCorrectionTab] = useState<CorrectionTab>("movements");
  const [poSeedQuery, setPoSeedQuery] = useState<string | undefined>();

  // Deep link: /ledger?txn=<uuid>, or Phase 3 seeds. Corrections search is free-text;
  // prefer item_code (searchable) over item_id (opaque UUID).
  // Catalog eliminate+redirect: /ledger?item_code=<to>&repoint_from=<from>&repoint_count=N
  // PO corrections: /ledger?tab=purchase_orders&q=<po_number_or_uuid>
  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const tab = resolveCorrectionTab(params.get("tab"));
    if (tab) setCorrectionTab(tab);

    const txn = params.get("txn");
    const itemCode = params.get("item_code") ?? params.get("item_id");
    const movement = params.get("movement_type");
    const repointFrom = params.get("repoint_from")?.trim() || "";
    const repointTo = (params.get("repoint_to")?.trim() || itemCode || "").trim();
    const repointCountRaw = Number(params.get("repoint_count") || "0");
    const repointCount = Number.isFinite(repointCountRaw) ? Math.max(0, Math.floor(repointCountRaw)) : 0;
    if (repointFrom && repointTo && repointCount > 0) {
      setRepointNotice({ from: repointFrom, to: repointTo, count: repointCount });
    }
    const poQ = (params.get("q") ?? params.get("po") ?? "").trim();
    if (tab === "purchase_orders") {
      if (poQ) setPoSeedQuery(poQ);
      return;
    }
    // Explicit non-movement tabs win over txn/item seeds so deep links stay put.
    if (tab && tab !== "movements") {
      return;
    }
    const seed = txn || [itemCode, movement].filter(Boolean).join(" ");
    if (seed) {
      setCorrectionTab("movements");
      setQuery(seed);
      searchRef.current?.focus();
    }
  }, []);

  useEffect(() => {
    const handle = window.setTimeout(() => setDebouncedQuery(query.trim()), 280);
    return () => window.clearTimeout(handle);
  }, [query]);

  const skipTxnSearch = Boolean(selected && debouncedQuery === selected.transaction_id);
  const txnSearchQuery = useQuery({
    queryKey: [...keys.resource("ledger-transactions").list(), debouncedQuery],
    enabled: debouncedQuery.length >= 2 && !skipTxnSearch,
    queryFn: ({ signal }) =>
      apiFetch<{ items: LedgerSearchHit[] }>("ledger/transactions", {
        searchParams: { q: debouncedQuery, limit: "20" },
        signal,
      }),
  });
  // Keep remapped review hits open after catalog redirect; otherwise collapse on pick.
  const hits =
    debouncedQuery.length < 2
      ? []
      : skipTxnSearch && !repointNotice
        ? []
        : (txnSearchQuery.data?.items ?? []);
  const searching = txnSearchQuery.isFetching;
  useEffect(() => {
    if (!txnSearchQuery.error) return;
    setError(formatApiError(txnSearchQuery.error));
  }, [txnSearchQuery.error]);
  useEffect(() => {
    if (txnSearchQuery.isSuccess) setError(null);
  }, [txnSearchQuery.isSuccess, txnSearchQuery.dataUpdatedAt]);

  if (!settings.ledger_module_enabled) {
    return (
      <div className="max-w-xl">
        <ModuleDisabledNotice guidance={t.admin.ledgerModuleDisabled} />
      </div>
    );
  }

  function pickHit(hit: LedgerSearchHit) {
    if (hit.already_corrected) return;
    setSelected(hit);
    setQuery(hit.transaction_id);
    setManualTxnId("");
    setShowAdvanced(false);
  }

  function clearSelection() {
    setSelected(null);
    setQuery("");
    setManualTxnId("");
    searchRef.current?.focus();
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitLock.current) return;
    setError(null);
    setResult(null);
    const originalId = (
      selected?.transaction_id ||
      manualTxnId.trim() ||
      query.trim()
    ).trim();
    if (!originalId) {
      setError({
        title: lg.searchRequiredTitle,
        guidance: lg.searchRequiredGuidance,
      });
      return;
    }
    if (selected?.already_corrected) {
      setError({
        title: lg.alreadyCorrectedTitle,
        guidance: lg.alreadyCorrectedGuidance,
      });
      return;
    }
    submitLock.current = true;
    try {
      const response = await correctionMutation.mutateAsync({ original_transaction_id: originalId });
      setResult(response);
      clearSelection();
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      submitLock.current = false;
    }
  }

  function formatHit(hit: LedgerSearchHit): string {
    const when = hit.occurred_at ? formatDateTime(hit.occurred_at, locale) : "";
    const actor = hit.actor_display_name || hit.actor_email || lg.unknownActor;
    const lot = hit.lot_code ? ` · ${lg.lotPrefix} ${hit.lot_code}` : "";
    return `${hit.movement_type} · ${hit.item_code} ${hit.item_name} · ${hit.quantity} ${hit.quantity_uom} · ${hit.bin_code}${lot} · ${actor} · ${when}`;
  }

  const canSubmit =
    Boolean(selected && !selected.already_corrected) ||
    Boolean(manualTxnId.trim()) ||
    (showAdvanced && Boolean(query.trim()));

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={lg.title} helpSlug="ledger" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{lg.subtitle}</p>
        <div className="mt-4 flex flex-wrap gap-2 border-b border-line">
          <button
            type="button"
            className={`px-3 py-2 text-sm border-b-2 -mb-px ${
              correctionTab === "movements"
                ? "border-teal text-ink font-medium"
                : "border-transparent text-ink-muted hover:text-ink"
            }`}
            onClick={() => setCorrectionTab("movements")}
          >
            {lg.tabMovements}
          </button>
          <button
            type="button"
            className={`px-3 py-2 text-sm border-b-2 -mb-px ${
              correctionTab === "purchase_orders"
                ? "border-teal text-ink font-medium"
                : "border-transparent text-ink-muted hover:text-ink"
            }`}
            onClick={() => setCorrectionTab("purchase_orders")}
          >
            {lg.tabPurchaseOrders}
          </button>
          <button
            type="button"
            className={`px-3 py-2 text-sm border-b-2 -mb-px ${
              correctionTab === "transfers"
                ? "border-teal text-ink font-medium"
                : "border-transparent text-ink-muted hover:text-ink"
            }`}
            onClick={() => setCorrectionTab("transfers")}
          >
            {lg.tabTransfers}
          </button>
          <button
            type="button"
            className={`px-3 py-2 text-sm border-b-2 -mb-px ${
              correctionTab === "audit"
                ? "border-teal text-ink font-medium"
                : "border-transparent text-ink-muted hover:text-ink"
            }`}
            onClick={() => setCorrectionTab("audit")}
          >
            {lg.tabAudit}
          </button>
        </div>
      </header>

      {correctionTab === "purchase_orders" ? (
        <PurchaseOrderCorrectionPanel initialQuery={poSeedQuery} />
      ) : null}
      {correctionTab === "transfers" ? <TransferCorrectionPanel /> : null}
      {correctionTab === "audit" ? <CorrectionAuditPanel /> : null}

      {correctionTab === "movements" && error ? (
        <ErrorPanel title={error.title} guidance={error.guidance} />
      ) : null}

      {correctionTab === "movements" && result ? (
        <div className="vp-list px-4 py-3 text-sm space-y-1">
          <p className="font-medium text-teal-deep">{lg.correctionPosted}</p>
          <p className="code text-xs">
            {lg.originalPrefix} {result.original_transaction_id}
          </p>
          <p className="code text-xs">
            {lg.correctionPrefix} {result.correction_transaction_id} · {lg.qtyPrefix}{" "}
            {result.quantity}
          </p>
        </div>
      ) : null}

      {correctionTab === "movements" && repointNotice ? (
        <FocusAlert
          focusKey={`${repointNotice.from}:${repointNotice.to}:${repointNotice.count}`}
          className="rounded border border-warn/50 bg-warn-soft px-4 py-3.5 text-sm text-ink shadow-[var(--shadow-soft)] space-y-1"
        >
          <p className="font-medium text-warn">{lg.repointBannerTitle}</p>
          <p className="text-ink leading-relaxed">
            {lg.repointBannerBody
              .replace("{from}", repointNotice.from)
              .replace("{to}", repointNotice.to)
              .replace("{count}", String(repointNotice.count))}
          </p>
          <p className="text-ink-muted text-xs leading-relaxed">{lg.repointBannerHint}</p>
        </FocusAlert>
      ) : null}

      {correctionTab === "movements" ? (
      <form onSubmit={submit} className="grid gap-4 vp-panel">
        <div>
          <p className="font-medium">{lg.formTitle}</p>
          <p className="text-sm text-ink-muted mt-1">{lg.formHint}</p>
        </div>

        <FormField label={lg.searchLabel} description={lg.searchHelp}>
          <div className="relative">
            <input
              ref={searchRef}
              type="search"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setSelected(null);
              }}
              placeholder={lg.searchPlaceholder}
              autoComplete="off"
              role="combobox"
              aria-expanded={hits.length > 0}
              aria-controls={listboxId}
              aria-autocomplete="list"
              className="w-full border border-line px-2.5 py-2"
            />
            {searching ? (
              <p className="text-xs text-ink-muted mt-1.5">{lg.searching}</p>
            ) : null}
            {hits.length > 0 && !repointNotice ? (
              <ul
                id={listboxId}
                role="listbox"
                className="absolute z-20 mt-1 max-h-72 w-full overflow-auto border border-line bg-surface-raised shadow-[var(--shadow-soft)]"
              >
                {hits.map((hit) => (
                  <li key={hit.transaction_id} role="option" aria-selected={selected?.transaction_id === hit.transaction_id}>
                    <button
                      type="button"
                      disabled={hit.already_corrected}
                      onClick={() => pickHit(hit)}
                      className={`w-full text-left px-3 py-2.5 text-sm border-b border-line/70 last:border-0 ${
                        hit.already_corrected
                          ? "opacity-50 cursor-not-allowed"
                          : "hover:bg-teal-soft/60"
                      }`}
                    >
                      <span className="font-medium block">
                        {hit.movement_type} · {hit.item_code} — {hit.item_name}
                      </span>
                      <span className="text-xs text-ink-muted block mt-0.5">
                        {formatHit(hit)}
                      </span>
                      {hit.already_corrected ? (
                        <span className="text-xs text-block block mt-1">
                          {lg.alreadyCorrectedBadge}
                        </span>
                      ) : null}
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        </FormField>

        {repointNotice && hits.length > 0 ? (
          <div className="space-y-2">
            <p className="text-sm font-medium text-ink">{lg.repointResultsTitle}</p>
            <ul
              id={listboxId}
              role="listbox"
              className="max-h-80 overflow-auto border border-line bg-surface-raised"
            >
              {hits.map((hit) => (
                <li key={hit.transaction_id} role="option" aria-selected={selected?.transaction_id === hit.transaction_id}>
                  <button
                    type="button"
                    disabled={hit.already_corrected}
                    onClick={() => pickHit(hit)}
                    className={`w-full text-left px-3 py-2.5 text-sm border-b border-line/70 last:border-0 ${
                      selected?.transaction_id === hit.transaction_id
                        ? "bg-teal-soft/50"
                        : hit.already_corrected
                          ? "opacity-50 cursor-not-allowed"
                          : "hover:bg-teal-soft/60"
                    }`}
                  >
                    <span className="font-medium block">
                      {hit.movement_type} · {hit.item_code} — {hit.item_name}
                    </span>
                    <span className="text-xs text-ink-muted block mt-0.5">
                      {formatHit(hit)}
                    </span>
                    {hit.already_corrected ? (
                      <span className="text-xs text-block block mt-1">
                        {lg.alreadyCorrectedBadge}
                      </span>
                    ) : null}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {selected ? (
          <div className="rounded border border-teal/30 bg-teal-soft/30 px-3 py-2.5 text-sm space-y-1">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <p className="font-medium">{lg.selectedTitle}</p>
              <button
                type="button"
                className="text-xs underline text-ink-muted hover:text-ink"
                onClick={clearSelection}
              >
                {lg.clearSelection}
              </button>
            </div>
            <p>{formatHit(selected)}</p>
            <p className="code text-xs text-ink-muted">{selected.transaction_id}</p>
          </div>
        ) : null}

        <div className="space-y-2">
          <button
            type="button"
            className="text-sm underline text-ink-muted hover:text-ink"
            onClick={() => setShowAdvanced((prev) => !prev)}
          >
            {showAdvanced ? lg.hidePasteUuid : lg.showPasteUuid}
          </button>
          {showAdvanced ? (
            <FormField label={lg.originalTxPlaceholder} description={lg.originalTxHelp}>
              <input
                value={manualTxnId}
                onChange={(event) => {
                  setManualTxnId(event.target.value);
                  setSelected(null);
                }}
                placeholder={lg.originalTxPlaceholder}
                className="w-full border border-line px-2.5 py-2 code text-xs"
              />
            </FormField>
          ) : null}
        </div>

        <button
          type="submit"
          disabled={!canSubmit || correctionMutation.isPending}
          className="vp-btn-primary px-4 py-2 justify-self-start disabled:opacity-40"
        >
          {lg.postCorrection}
        </button>
      </form>
      ) : null}
    </div>
  );
}
