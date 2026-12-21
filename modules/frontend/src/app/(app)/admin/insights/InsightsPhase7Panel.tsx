"use client";

import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { useMessages } from "@/i18n/LocaleProvider";
import { formatApiError } from "@/lib/api";
import {
  appendFxRate,
  exportInsightsConfig,
  getFxPolicy,
  importInsightsConfig,
  saveFxPolicy,
  type ConfigTemplate,
  type FxPolicy,
} from "@/lib/insightsAdmin";

const fieldClass = "vp-input mt-1 w-full text-sm";

/** Reporting currency, exchange rates, and configuration files. */
export function InsightsPhase7Panel() {
  const { auth } = useSelectedBin();
  const t = useMessages();
  const copy = t.insights;
  const queryClient = useQueryClient();
  const fxPolicyQueryKey = useMemo(
    () =>
      createQueryKeys({
        tenantId: auth.tenant_id,
        principalId: auth.user_id,
      })
        .resource("insights-fx-policy")
        .details(),
    [auth.tenant_id, auth.user_id],
  );
  const [currency, setCurrency] = useState("");
  const [fromCurrency, setFromCurrency] = useState("USD");
  const [toCurrency, setToCurrency] = useState("EUR");
  const [rate, setRate] = useState("");
  const [effectiveOn, setEffectiveOn] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [mutationError, setMutationError] = useState<string | null>(null);

  const fxPolicyQuery = useQuery({
    queryKey: fxPolicyQueryKey,
    queryFn: () => getFxPolicy(),
  });

  useEffect(() => {
    if (!fxPolicyQuery.data) return;
    setCurrency(fxPolicyQuery.data.reporting_currency ?? "");
  }, [fxPolicyQuery.data]);

  const savePolicyMutation = useMutation({
    mutationFn: idempotentMutation<
      { reporting_currency: string | null; expected_version: number },
      FxPolicy
    >((body, idempotencyKey) => saveFxPolicy(body, idempotencyKey)),
    onSuccess: (saved) => {
      queryClient.setQueryData(fxPolicyQueryKey, saved);
      setMessage(copy.viewSaved);
    },
    onError: (err) => {
      setMutationError(formatApiError(err).guidance);
    },
  });

  const appendRateMutation = useMutation({
    mutationFn: idempotentMutation<
      { from_currency: string; to_currency: string; rate: string; effective_on: string },
      FxPolicy["rates"][number]
    >((body, idempotencyKey) => appendFxRate(body, idempotencyKey)),
    onSuccess: async () => {
      setRate("");
      setMessage(copy.viewSaved);
      await queryClient.invalidateQueries({ queryKey: fxPolicyQueryKey });
    },
    onError: (err) => {
      setMutationError(formatApiError(err).guidance);
    },
  });

  const exportConfigMutation = useMutation({
    mutationFn: idempotentMutation<void, ConfigTemplate>((_vars, idempotencyKey) =>
      exportInsightsConfig(idempotencyKey),
    ),
    onSuccess: (file) => {
      const blob = new Blob([JSON.stringify(file, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "insights-configuration.json";
      link.click();
      URL.revokeObjectURL(url);
    },
    onError: (err) => {
      setMutationError(formatApiError(err).guidance);
    },
  });

  const importConfigMutation = useMutation({
    mutationFn: idempotentMutation<ConfigTemplate, { applied: number }>((body, idempotencyKey) =>
      importInsightsConfig(body, idempotencyKey),
    ),
    onSuccess: (result) => {
      setMessage(copy.configImported.replace("{n}", String(result.applied)));
    },
    onError: (err) => {
      setMutationError(formatApiError(err).guidance);
    },
  });

  const policy = fxPolicyQuery.data ?? null;
  const error =
    mutationError ?? (fxPolicyQuery.error ? formatApiError(fxPolicyQuery.error).guidance : null);
  const busy =
    savePolicyMutation.isPending ||
    appendRateMutation.isPending ||
    exportConfigMutation.isPending ||
    importConfigMutation.isPending;

  async function saveCurrency(event: FormEvent) {
    event.preventDefault();
    setMutationError(null);
    await savePolicyMutation
      .mutateAsync({
        reporting_currency: currency.trim() ? currency.trim().toUpperCase() : null,
        expected_version: policy?.version ?? 0,
      })
      .catch(() => undefined);
  }

  async function addRate(event: FormEvent) {
    event.preventDefault();
    setMutationError(null);
    await appendRateMutation
      .mutateAsync({
        from_currency: fromCurrency,
        to_currency: toCurrency,
        rate,
        effective_on: effectiveOn,
      })
      .catch(() => undefined);
  }

  async function clearCurrency() {
    setMutationError(null);
    setCurrency("");
    await savePolicyMutation
      .mutateAsync({
        reporting_currency: null,
        expected_version: policy?.version ?? 0,
      })
      .catch(() => undefined);
  }

  async function downloadConfig() {
    setMutationError(null);
    await exportConfigMutation.mutateAsync(undefined).catch(() => undefined);
  }

  async function onImport(file: File) {
    setMutationError(null);
    let parsed: ConfigTemplate;
    try {
      parsed = JSON.parse(await file.text()) as ConfigTemplate;
    } catch {
      setMutationError(copy.configInvalid);
      return;
    }
    await importConfigMutation.mutateAsync(parsed).catch(() => undefined);
  }

  return (
    <section id="insights-phase7" className="vp-insights-admin__section" data-testid="insights-phase7">
      <header className="vp-insights-admin__section-head">
        <h2>{copy.reportingCurrency}</h2>
        <p>{copy.configTemplateHint}</p>
      </header>
      {error ? <ErrorPanel title={t.errors.actionFailedTitle} guidance={error} /> : null}
      {message ? <p className="vp-success text-sm font-medium m-0">{message}</p> : null}
      <div className="vp-insights-admin__panel">
        <form
          onSubmit={(event) => void saveCurrency(event)}
          className="vp-insights-admin__form vp-insights-admin__form--2"
        >
          <label className="space-y-0.5 text-sm">
            <span className="font-medium">{copy.reportingCurrency}</span>
            <input
              value={currency}
              onChange={(event) => setCurrency(event.target.value)}
              maxLength={3}
              className={fieldClass}
              aria-label={copy.reportingCurrency}
              autoComplete="off"
              spellCheck={false}
            />
          </label>
          <div className="vp-insights-admin__actions sm:self-end">
            <button type="submit" disabled={busy} className="vp-btn-primary px-3 text-sm disabled:opacity-60">
              {copy.fxSave}
            </button>
            <button
              type="button"
              disabled={busy}
              className="vp-btn-ghost border border-line px-3 text-sm disabled:opacity-60"
              onClick={() => void clearCurrency()}
            >
              {copy.fxClear}
            </button>
          </div>
        </form>
        <form
          onSubmit={(event) => void addRate(event)}
          className="vp-insights-admin__form vp-insights-admin__form--fx"
        >
          <label className="space-y-0.5 text-sm">
            <span className="font-medium">{copy.fxFrom}</span>
            <input
              value={fromCurrency}
              onChange={(event) => setFromCurrency(event.target.value)}
              className={fieldClass}
              maxLength={3}
              spellCheck={false}
            />
          </label>
          <label className="space-y-0.5 text-sm">
            <span className="font-medium">{copy.fxTo}</span>
            <input
              value={toCurrency}
              onChange={(event) => setToCurrency(event.target.value)}
              className={fieldClass}
              maxLength={3}
              spellCheck={false}
            />
          </label>
          <label className="space-y-0.5 text-sm">
            <span className="font-medium">{copy.fxRate}</span>
            <input
              value={rate}
              onChange={(event) => setRate(event.target.value)}
              inputMode="decimal"
              className={fieldClass}
              required
            />
          </label>
          <label className="space-y-0.5 text-sm">
            <span className="font-medium">{copy.fxEffective}</span>
            <input
              type="date"
              value={effectiveOn}
              onChange={(event) => setEffectiveOn(event.target.value)}
              className={fieldClass}
              required
            />
          </label>
          <div className="vp-insights-admin__actions self-end">
            <button type="submit" disabled={busy} className="vp-btn-primary px-3 text-sm disabled:opacity-60">
              {copy.fxAdd}
            </button>
          </div>
        </form>
        {policy && policy.rates.length > 0 ? (
          <ul className="vp-insights-admin__audit m-0">
            {policy.rates.map((row) => (
              <li key={row.id} className="vp-insights-admin__audit-item text-sm tabular-nums">
                {row.effective_on}: {row.from_currency} → {row.to_currency} × {row.rate}
              </li>
            ))}
          </ul>
        ) : null}
        <div className="vp-insights-admin__actions">
          <button
            type="button"
            disabled={busy}
            className="vp-btn-ghost border border-line px-3 text-sm disabled:opacity-60"
            onClick={() => void downloadConfig()}
          >
            {copy.configExport}
          </button>
          <label className="vp-btn-ghost border border-line px-3 text-sm inline-flex items-center cursor-pointer">
            {copy.configImport}
            <input
              type="file"
              accept="application/json"
              disabled={busy}
              className="sr-only"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) void onImport(file);
              }}
            />
          </label>
        </div>
      </div>
    </section>
  );
}
