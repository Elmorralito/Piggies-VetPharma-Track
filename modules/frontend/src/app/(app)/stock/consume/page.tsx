"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import Link from "next/link";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { FormField } from "@/components/FormField";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { ApiClientError } from "@/lib/errors";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { optionalIsoDateTime } from "@/lib/optionalIsoDateTime";
import { productMatchesBarnStage, type ProductionStage } from "@/lib/productionStage";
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

function formatLotLabel(lot: LotOption): string {
  const qty = lot.quantity_on_hand;
  const expiry = lot.expiry_date ? ` · exp ${lot.expiry_date}` : "";
  return `${lot.lot_code} (${qty} on hand${expiry})`;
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

  useEffect(() => {
    void (async () => {
      try {
        const data = await apiFetch<{ items: InventoryItem[] }>("items", {
          searchParams: { limit: "200" },
        });
        setItems(data.items ?? []);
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
  }, []);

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
    }
  }

  const pageTitle = fefoEnabled ? m.titleFefo : m.titleLot;
  const pageSubtitle = fefoEnabled ? m.subtitleFefo : m.subtitleLot;

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <ModuleTitle title={pageTitle} helpSlug="consume" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{pageSubtitle}</p>
      </header>

      {!selectedBinId ? (
        <p className="vp-callout-warn px-4 py-3 text-sm">
          {c.selectBinSpine}
        </p>
      ) : (
        <p className="text-sm code text-ink-muted">
          {m.binPrefix} {selectedBinId}
        </p>
      )}

      {error ? (
        <ErrorPanel
          title={error.title}
          guidance={error.guidance}
          complianceHref={error.vfd}
        />
      ) : null}
      {result ? (
        <p className="vp-success text-sm font-medium whitespace-pre-line">{result}</p>
      ) : null}

      <form onSubmit={onSubmit} className="space-y-5">
        <FormField label="Occurred at (optional)" description="Leave blank to use server time (UTC now).">
          <input name="occurred_at" type="datetime-local" className="w-full border border-line px-2.5 py-2" />
        </FormField>
        <div className="flex items-center justify-between gap-3">
          <h3 className="font-medium">{m.linesHeading}</h3>
          <button
            type="button"
            className="border border-line px-3 py-1 text-sm"
            onClick={() => setLines((prev) => [...prev, newLine()])}
          >
            {m.addLine}
          </button>
        </div>
        {stageLimited ? (
          <label className="flex items-center gap-2 text-sm text-ink-muted">
            <input
              type="checkbox"
              checked={showAllProducts}
              onChange={(event) => setShowAllProducts(event.target.checked)}
            />
            {m.showAllProducts}
          </label>
        ) : null}
        {stageLimited && !showAllProducts ? (
          <p className="text-xs text-ink-muted">{m.stageLimited}</p>
        ) : null}

        {lines.map((line, index) => {
          const vfdNeeded = needsVfd(line.item_id);
          return (
            <div
              key={line.key}
              className="space-y-3 border-t border-line/70 pt-4 first:border-t-0 first:pt-0"
            >
              <div className="flex items-center justify-between gap-2">
                <p className="text-sm text-ink-muted">
                  {m.lineLabel.replace("{n}", String(index + 1))}
                </p>
                {lines.length > 1 ? (
                  <button
                    type="button"
                    className="text-sm text-block underline"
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
                  className="w-full border border-line px-2.5 py-2"
                >
                  <option value="">{m.selectItem}</option>
                  {items
                    .filter(
                      (item) =>
                        item.id === line.item_id ||
                        showAllProducts ||
                        productMatchesBarnStage(item.stage_applicability, workingStage, stages),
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
                      className="w-full border border-line px-2.5 py-2 code text-xs"
                      disabled={!line.item_id || line.lotsLoading}
                    >
                      <option value="">
                        {line.lotsLoading ? "…" : m.selectLot}
                      </option>
                      {line.lots.map((lot) => (
                        <option key={lot.lot_id} value={lot.lot_id}>
                          {formatLotLabel(lot)}
                        </option>
                      ))}
                    </select>
                  </FormField>
                  {line.item_id && !line.lotsLoading && line.lots.length === 0 ? (
                    <p className="text-xs text-block">{m.noLotsPrefix}</p>
                  ) : null}
                </div>
              ) : null}
              <div className="grid sm:grid-cols-2 gap-3">
                <FormField label={c.quantity} description={c.quantityHelp}>
                  <input
                    required
                    type="number"
                    step="any"
                    min="0.000001"
                    value={line.quantity}
                    onChange={(e) => updateLine(line.key, { quantity: e.target.value })}
                    className="w-full border border-line px-2.5 py-2"
                  />
                </FormField>
                <FormField label={c.uom} description={c.uomHelp}>
                  {(() => {
                    const item = itemFor(line.item_id);
                    const baseUnit = units.find((u) => u.code === item?.base_uom);
                    const filtered = baseUnit
                      ? units.filter((u) => u.type_id === baseUnit.type_id)
                      : units;
                    if (filtered.length === 0) {
                      return (
                        <input
                          required
                          value={line.quantity_uom}
                          onChange={(e) =>
                            updateLine(line.key, { quantity_uom: e.target.value })
                          }
                          className="w-full border border-line px-2.5 py-2"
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
                        className="w-full border border-line px-2.5 py-2"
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
              {vfdNeeded ? (
                <div className="space-y-1">
                  <FormField label={m.vfdLabel} description={m.vfdSelectHelp}>
                    <select
                      required
                      value={line.vfd_id}
                      onChange={(e) => updateLine(line.key, { vfd_id: e.target.value })}
                      className="w-full border border-line px-2.5 py-2 code text-xs"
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
                    <p className="text-xs text-block">
                      {m.noVfdsPrefix}{" "}
                      <Link href="/compliance" className="underline">
                        {m.issueOne}
                      </Link>
                      .
                    </p>
                  ) : null}
                </div>
              ) : null}
            </div>
          );
        })}

        <button
          type="submit"
          className="bg-teal text-surface-raised px-4 py-2 disabled:opacity-50"
          disabled={!selectedBinId}
        >
          {m.consumeButton}
        </button>
      </form>
    </div>
  );
}
