"use client";

import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FocusAlert } from "@/components/FocusAlert";
import { ModuleDisabledNotice } from "@/components/ModuleDisabledNotice";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { ApiClientError } from "@/lib/errors";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { optionalIsoDateTime } from "@/lib/optionalIsoDateTime";
import { allowedConsumeUnitsForBin, previewBaseWeight } from "@/lib/feedStorage";
import { productMatchesBarnStage, type ProductionStage } from "@/lib/productionStage";
import { getInventoryItems } from "@/lib/referenceData";
import type { InventoryItem, SiteNode } from "@/lib/types";

type VfdOption = { id: string; authorization_code: string; version: number };

type LotOption = {
  lot_id: string;
  lot_code: string;
  quantity_on_hand: string;
  expiry_date: string | null;
  received_at: string;
};

type ConsumeLine = {
  key: string;
  item_id: string;
  quantity: string;
  quantity_uom: string;
  vfd_id: string;
  lot_id: string;
  lots: LotOption[];
  lotsLoading: boolean;
};

function newLine(): ConsumeLine {
  return {
    key: crypto.randomUUID(),
    item_id: "",
    quantity: "",
    quantity_uom: "",
    vfd_id: "",
    lot_id: "",
    lots: [],
    lotsLoading: false,
  };
}

function binNodeForId(sites: SiteNode[], binId: string | null) {
  if (!binId) return null;
  for (const site of sites) {
    for (const barn of site.barns) {
      for (const pen of barn.pens) {
        const bin = pen.bins.find((row) => row.id === binId);
        if (bin) return bin;
      }
    }
  }
  return null;
}

function formatLotLabel(
  lot: LotOption,
  copy: { lotOption: string; lotExpiry: string },
): string {
  const expiry = lot.expiry_date
    ? copy.lotExpiry.replace("{date}", lot.expiry_date)
    : "";
  return copy.lotOption
    .replace("{code}", lot.lot_code)
    .replace("{qty}", lot.quantity_on_hand)
    .replace("{expiry}", expiry);
}

export default function ConsumePage() {
  const t = useMessages();
  const c = t.common;
  const m = t.consume;
  const { selectedBinId, settings, sites } = useSelectedBin();
  const fefoEnabled = settings.fefo_consume_enabled !== false;
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [stages, setStages] = useState<ProductionStage[]>([]);
  const [showAllProducts, setShowAllProducts] = useState(false);
  const [units, setUnits] = useState<
    { code: string; name: string; type_id: string; type_code: string }[]
  >([]);
  const [vfds, setVfds] = useState<VfdOption[]>([]);
  const [lines, setLines] = useState<ConsumeLine[]>([newLine()]);
  const searchParams = useSearchParams();
  const seededItem = useRef(false);
  useEffect(() => {
    const itemId = searchParams.get("item_id");
    if (!itemId || seededItem.current) return;
    seededItem.current = true;
    setLines((prev) => {
      if (prev.some((line) => line.item_id)) return prev;
      return [{ ...newLine(), item_id: itemId }];
    });
  }, [searchParams]);
  const workingStage = useMemo(() => {
    const bin = binNodeForId(sites, selectedBinId);
    if (!bin?.production_stage_code) return null;
    return {
      code: bin.production_stage_code,
      appliesToAll: Boolean(bin.production_stage_applies_to_all),
    };
  }, [sites, selectedBinId]);
  const stageLimited = Boolean(workingStage && !workingStage.appliesToAll);

  useEffect(() => {
    setShowAllProducts(false);
  }, [selectedBinId]);
  const [idempotencyKey, setIdempotencyKey] = useState(newIdempotencyKey);
  const [error, setError] = useState<{ title: string; guidance: string; vfd?: boolean } | null>(
    null,
  );
  const [result, setResult] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const submitLock = useRef(false);

  useEffect(() => {
    if (!settings.consume_module_enabled) return;
    void (async () => {
      try {
        setItems(await getInventoryItems());
        try {
          const stageData = await apiFetch<{ items: ProductionStage[] }>("production-stages");
          setStages(stageData.items ?? []);
        } catch {
          setStages([]);
        }
        try {
          const vfdData = await apiFetch<{ items?: VfdOption[]; vfds?: VfdOption[] }>(
            "compliance/vfds",
            { searchParams: { limit: "200" } },
          );
          setVfds(vfdData.items ?? vfdData.vfds ?? []);
        } catch {
          setVfds([]);
        }
        try {
          const uomData = await apiFetch<{
            items: { code: string; name: string; type_id: string; type_code: string }[];
          }>("uom/units");
          setUnits(uomData.items ?? []);
        } catch {
          setUnits([]);
        }
      } catch (err) {
        setError({ ...formatApiError(err) });
      }
    })();
  }, [settings.consume_module_enabled]);

  function itemFor(itemId: string) {
    return items.find((i) => i.id === itemId);
  }

  function needsVfd(itemId: string) {
    const item = itemFor(itemId);
    return Boolean(item?.requires_vfd ?? item?.medical?.requires_vfd);
  }

  async function loadLotsForLine(lineKey: string, itemId: string) {
    if (!selectedBinId || !itemId || fefoEnabled) return;
    setLines((prev) =>
      prev.map((line) =>
        line.key === lineKey ? { ...line, lotsLoading: true, lots: [], lot_id: "" } : line,
      ),
    );
    try {
      const data = await apiFetch<{ lots: LotOption[] }>(
        `stock/bins/${selectedBinId}/lots`,
        { searchParams: { item_id: itemId } },
      );
      setLines((prev) =>
        prev.map((line) =>
          line.key === lineKey
            ? { ...line, lots: data.lots ?? [], lotsLoading: false }
            : line,
        ),
      );
    } catch {
      setLines((prev) =>
        prev.map((line) =>
          line.key === lineKey ? { ...line, lots: [], lotsLoading: false } : line,
        ),
      );
    }
  }

  function updateLine(key: string, patch: Partial<ConsumeLine>) {
    setLines((prev) =>
      prev.map((line) => {
        if (line.key !== key) return line;
        const next = { ...line, ...patch };
        if (patch.item_id !== undefined) {
          const item = itemFor(patch.item_id);
          next.quantity_uom = item?.base_uom ?? "";
          next.vfd_id = "";
          next.lot_id = "";
          next.lots = [];
          void (async () => {
            if (!patch.item_id) return;
            try {
              const detail = await apiFetch<InventoryItem>(`items/${patch.item_id}`);
              setItems((curr) =>
                curr.map((row) =>
                  row.id === patch.item_id
                    ? {
                        ...row,
                        ...detail,
                        requires_vfd:
                          detail.requires_vfd ?? detail.medical?.requires_vfd ?? false,
                      }
                    : row,
                ),
              );
            } catch {
              // Server still enforces VFD on consume.
            }
          })();
          void loadLotsForLine(key, patch.item_id);
        }
        return next;
      }),
    );
  }

  useEffect(() => {
    if (fefoEnabled || !selectedBinId) return;
    for (const line of lines) {
      if (line.item_id && line.lots.length === 0 && !line.lotsLoading) {
        void loadLotsForLine(line.key, line.item_id);
      }
    }
    // Reload lots when bin or FEFO mode changes; line keys handled inside.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBinId, fefoEnabled]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitLock.current || submitting) return;
    setError(null);
    setResult(null);
    if (!selectedBinId) {
      setError({
        title: c.binRequiredTitle,
        guidance: m.binRequiredGuidance,
      });
      return;
    }

    const payloadLines = lines.filter((line) => line.item_id && line.quantity);
    if (payloadLines.length === 0) {
      setError({
        title: m.linesRequiredTitle,
        guidance: m.linesRequiredGuidance,
      });
      return;
    }

    for (const line of payloadLines) {
      if (!fefoEnabled && !line.lot_id) {
        setError({
          title: m.lotRequiredTitle,
          guidance: m.lotRequiredGuidance,
        });
        return;
      }
      if (needsVfd(line.item_id) && !line.vfd_id) {
        setError({
          title: m.vfdRequiredTitle,
          guidance: m.vfdRequiredGuidance,
          vfd: true,
        });
        return;
      }
    }

    const summary = payloadLines
      .map((line) => {
        const code = itemFor(line.item_id)?.code ?? "item";
        const lot = line.lot_id
          ? line.lots.find((row) => row.lot_id === line.lot_id)?.lot_code
          : null;
        return lot
          ? `${line.quantity} ${line.quantity_uom} ${code} [${lot}]`
          : `${line.quantity} ${line.quantity_uom} ${code}`;
      })
      .join(", ");
    const confirmed = window.confirm(
      m.confirmBulkConsume.replace("{summary}", summary).replace("{count}", String(payloadLines.length)),
    );
    if (!confirmed) return;

    const form = new FormData(event.currentTarget);
    const occurredAt = optionalIsoDateTime(form.get("occurred_at"));
    submitLock.current = true;
    setSubmitting(true);
    try {
      const response = await apiFetch<{
        legs: { input_transaction_id: string }[];
        line_results?: unknown[];
      }>("stock/consume", {
        method: "POST",
        idempotencyKey,
        body: {
          bin_id: selectedBinId,
          ...(occurredAt ? { occurred_at: occurredAt } : {}),
          lines: payloadLines.map((line) => ({
            item_id: line.item_id,
            quantity: line.quantity,
            quantity_uom: line.quantity_uom,
            vfd_id: line.vfd_id || null,
            ...(fefoEnabled ? {} : { lot_id: line.lot_id }),
          })),
        },
      });
      const txnIds = (response.legs ?? [])
        .map((leg) => leg.input_transaction_id)
        .filter(Boolean);
      const summaryMsg = m.consumedBulkSuccess
        .replace("{lines}", String(response.line_results?.length ?? payloadLines.length))
        .replace("{count}", String(response.legs?.length ?? 0));
      setResult(
        txnIds.length > 0
          ? `${summaryMsg}\n${m.txnIdsLabel} ${txnIds.map((id) => `${m.txnIdPrefix} ${id}`).join(" · ")}`
          : summaryMsg,
      );
      setLines([newLine()]);
      setIdempotencyKey(newIdempotencyKey());
    } catch (err) {
      const formatted = formatApiError(err);
      const vfd =
        err instanceof ApiClientError &&
        (err.errorCode === "VFD_AUTHORIZATION_REQUIRED" ||
          err.errorCode === "VFD_NOT_APPLICABLE");
      setError({ ...formatted, vfd });
      if (
        err instanceof ApiClientError &&
        err.errorCode === "IDEMPOTENCY_KEY_CONFLICT"
      ) {
        setIdempotencyKey(newIdempotencyKey());
      }
    } finally {
      submitLock.current = false;
      setSubmitting(false);
    }
  }

  const pageTitle = fefoEnabled ? m.titleFefo : m.titleLot;
  const pageSubtitle = fefoEnabled ? m.subtitleFefo : m.subtitleLot;

  const fieldClass = "vp-input w-full min-h-11 px-2.5 py-2 text-base sm:text-sm";
  const locked = submitting;

  if (!settings.consume_module_enabled) {
    return (
      <div className="max-w-xl">
        <ModuleDisabledNotice guidance={t.admin.consumeModuleDisabled} />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6 w-full min-w-0 max-w-4xl">
      <header className="vp-page-header space-y-1.5 max-w-prose">
        <ModuleTitle
          title={pageTitle}
          helpSlug="consume"
          headingClassName="text-2xl sm:text-3xl font-bold tracking-tight text-balance"
        />
        <p className="text-ink-muted leading-relaxed text-pretty text-sm sm:text-base">
          {pageSubtitle}
        </p>
      </header>

      {error ? (
        <ErrorPanel
          title={error.title}
          guidance={error.guidance}
          complianceHref={error.vfd}
        />
      ) : null}
      {result ? (
        <p
          role="status"
          className="vp-success text-sm font-medium whitespace-pre-line text-pretty"
        >
          {result}
        </p>
      ) : null}

      <form
        onSubmit={(event) => void onSubmit(event)}
        className="flex flex-col gap-7"
        aria-busy={locked || undefined}
      >
        <fieldset disabled={locked} className="flex flex-col gap-7 border-0 p-0 m-0 min-w-0">
          {/* Context strip: when + where of this consume event */}
          <section
            className="grid gap-4 sm:grid-cols-2 sm:gap-x-5 sm:items-end border-b border-line/70 pb-5"
            aria-label={m.contextAria}
          >
            <FormField label={m.occurredAtLabel} description={m.occurredAtHelp}>
              <input name="occurred_at" type="datetime-local" className={fieldClass} />
            </FormField>
            <div className="min-w-0 space-y-1.5">
              <p className="text-[0.6875rem] font-medium tracking-[0.04em] uppercase text-ink-muted">
                {m.binPrefix}
              </p>
              {!selectedBinId ? (
                <FocusAlert
                  focusKey="consume-select-bin"
                  className="vp-callout-warn px-3 py-2.5 text-sm text-pretty min-h-11 flex items-center"
                >
                  {c.selectBinSpine}
                </FocusAlert>
              ) : (
                <p
                  className="min-h-11 flex items-center rounded-sm border border-line/70 bg-surface-sunken/50 px-2.5 py-2 code text-sm text-ink break-all leading-snug"
                  title={selectedBinId}
                >
                  {selectedBinId}
                </p>
              )}
            </div>
          </section>

          {/* Line tickets */}
          <section className="flex flex-col gap-2.5" aria-labelledby="consume-lines-heading">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between sm:gap-3">
              <h3
                id="consume-lines-heading"
                className="text-base font-semibold tracking-tight text-ink text-balance"
              >
                {m.linesHeading}
              </h3>
              <button
                type="button"
                className="border border-line rounded-sm px-3 py-2 text-sm font-medium min-h-11 w-full sm:w-auto shrink-0 hover:bg-teal-soft/50 active:bg-teal-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal disabled:opacity-50"
                onClick={() => setLines((prev) => [...prev, newLine()])}
              >
                {m.addLine}
              </button>
            </div>
            {stageLimited ? (
              <label className="flex items-center gap-2 text-sm text-ink-muted min-h-11 cursor-pointer">
                <input
                  type="checkbox"
                  checked={showAllProducts}
                  onChange={(event) => setShowAllProducts(event.target.checked)}
                  className="h-5 w-5 accent-[var(--teal)]"
                />
                {m.showAllProducts}
              </label>
            ) : null}
            {stageLimited && !showAllProducts ? (
              <p className="text-xs text-ink-muted text-pretty leading-relaxed">{m.stageLimited}</p>
            ) : null}

            <ul className="flex flex-col gap-2.5 list-none p-0 m-0 mt-1">
              {lines.map((line, index) => {
                const vfdNeeded = needsVfd(line.item_id);
                return (
                  <li key={line.key} className="vp-tile space-y-2.5 min-w-0 py-3.5 px-3.5">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-[0.6875rem] font-medium tracking-[0.04em] uppercase text-ink-muted">
                        {m.lineLabel.replace("{n}", String(index + 1))}
                      </p>
                      {lines.length > 1 ? (
                        <button
                          type="button"
                          className="inline-flex items-center min-h-11 px-2 text-sm text-block underline underline-offset-2 hover:opacity-90 active:opacity-80 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
                          onClick={() =>
                            setLines((prev) => prev.filter((row) => row.key !== line.key))
                          }
                        >
                          {m.removeLine}
                        </button>
                      ) : null}
                    </div>
                    <FormField label={c.item} description={c.itemHelp}>
                      <select
                        required
                        value={line.item_id}
                        onChange={(e) => updateLine(line.key, { item_id: e.target.value })}
                        className={fieldClass}
                      >
                        <option value="">{m.selectItem}</option>
                        {items
                          .filter(
                            (item) =>
                              item.id === line.item_id ||
                              showAllProducts ||
                              productMatchesBarnStage(
                                item.stage_applicability,
                                workingStage,
                                stages,
                              ),
                          )
                          .map((item) => (
                            <option key={item.id} value={item.id}>
                              {item.code} — {item.name}
                            </option>
                          ))}
                      </select>
                    </FormField>
                    {!fefoEnabled ? (
                      <div className="space-y-1">
                        <FormField label={m.lotLabel} description={m.lotSelectHelp}>
                          <select
                            required
                            value={line.lot_id}
                            onChange={(e) => updateLine(line.key, { lot_id: e.target.value })}
                            className={`${fieldClass} code text-sm`}
                            disabled={!line.item_id || line.lotsLoading}
                          >
                            <option value="">
                              {line.lotsLoading ? "…" : m.selectLot}
                            </option>
                            {line.lots.map((lot) => (
                              <option key={lot.lot_id} value={lot.lot_id}>
                                {formatLotLabel(lot, m)}
                              </option>
                            ))}
                          </select>
                        </FormField>
                        {line.item_id && !line.lotsLoading && line.lots.length === 0 ? (
                          <p className="text-xs text-block text-pretty">{m.noLotsPrefix}</p>
                        ) : null}
                      </div>
                    ) : null}
                    <div className="grid grid-cols-1 min-[22rem]:grid-cols-2 gap-3">
                      <FormField label={c.quantity} description={c.quantityHelp} className="min-w-0">
                        <input
                          required
                          type="number"
                          step="any"
                          min="0.000001"
                          inputMode="decimal"
                          value={line.quantity}
                          onChange={(e) => updateLine(line.key, { quantity: e.target.value })}
                          className={`${fieldClass} tabular-nums`}
                        />
                      </FormField>
                      <FormField label={c.uom} description={c.uomHelp} className="min-w-0">
                        {(() => {
                          const item = itemFor(line.item_id);
                          const selectedBin = binNodeForId(sites, selectedBinId);
                          const filtered = allowedConsumeUnitsForBin(selectedBin, units, item);
                          if (filtered.length === 0) {
                            return (
                              <input
                                required
                                value={line.quantity_uom}
                                onChange={(e) =>
                                  updateLine(line.key, { quantity_uom: e.target.value })
                                }
                                className={fieldClass}
                              />
                            );
                          }
                          return (
                            <select
                              required
                              value={line.quantity_uom}
                              onChange={(e) =>
                                updateLine(line.key, { quantity_uom: e.target.value })
                              }
                              className={fieldClass}
                            >
                              <option value="">{c.select}</option>
                              {filtered.map((unit) => (
                                <option key={unit.code} value={unit.code}>
                                  {unit.code} — {unit.name}
                                </option>
                              ))}
                            </select>
                          );
                        })()}
                      </FormField>
                    </div>
                    {(() => {
                      const item = itemFor(line.item_id);
                      if (!item || item.item_class !== "feed_ingredient" || !line.quantity || !line.quantity_uom) {
                        return null;
                      }
                      const preview = previewBaseWeight({
                        quantity: line.quantity,
                        enteredUom: line.quantity_uom,
                        baseUom: item.base_uom,
                        sackWeight: item.sack_weight,
                        bulkDensity: item.bulk_density,
                      });
                      return (
                        <p className={`text-xs ${preview.ok ? "text-teal-deep font-medium" : "text-block"}`}>
                          {preview.ok
                            ? t.feedStorage.previewWillPost
                                .replace("{weight}", preview.weight)
                                .replace("{baseUom}", preview.baseUom)
                                .replace("{factor}", preview.factor)
                            : preview.reason === "missing_sack_weight"
                              ? t.feedStorage.previewMissingSackWeight
                              : preview.reason === "missing_bulk_density"
                                ? t.feedStorage.previewMissingBulkDensity
                                : t.feedStorage.previewNotConvertible}
                        </p>
                      );
                    })()}
                    {vfdNeeded ? (
                      <div className="space-y-1 border-t border-line/50 pt-3">
                        <FormField label={m.vfdLabel} description={m.vfdSelectHelp}>
                          <select
                            required
                            value={line.vfd_id}
                            onChange={(e) => updateLine(line.key, { vfd_id: e.target.value })}
                            className={`${fieldClass} code text-sm`}
                          >
                            <option value="">{m.selectVfd}</option>
                            {vfds.map((vfd) => (
                              <option key={vfd.id} value={vfd.id}>
                                {vfd.authorization_code} v{vfd.version}
                              </option>
                            ))}
                          </select>
                        </FormField>
                        {vfds.length === 0 ? (
                          <p className="text-xs text-block text-pretty">
                            {m.noVfdsPrefix}{" "}
                            <Link
                              href="/compliance"
                              className="underline underline-offset-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
                            >
                              {m.issueOne}
                            </Link>
                            .
                          </p>
                        ) : null}
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </section>
        </fieldset>

        <div className="sticky bottom-0 z-10 -mx-2 px-2 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] border-t border-line/60 bg-surface-raised/95 sm:static sm:mx-0 sm:px-0 sm:border-0 sm:bg-transparent sm:pt-1 sm:pb-0">
          <button
            type="submit"
            className="vp-btn-primary px-4 py-2.5 min-h-11 w-full sm:w-fit font-medium disabled:opacity-50"
            disabled={!selectedBinId || locked}
            aria-busy={locked || undefined}
          >
            {locked ? c.saving : m.consumeButton}
          </button>
        </div>
      </form>
    </div>
  );
}
