"use client";

import { FormEvent, useEffect, useState } from "react";

import { FocusAlert } from "@/components/FocusAlert";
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

const fieldClass = "mt-1 w-full border border-line px-2.5 py-2 text-sm";

/** Reporting currency, exchange rates, and configuration files. */
export function InsightsPhase7Panel() {
  const copy = useMessages().insights;
  const [policy, setPolicy] = useState<FxPolicy | null>(null);
  const [currency, setCurrency] = useState("");
  const [fromCurrency, setFromCurrency] = useState("USD");
  const [toCurrency, setToCurrency] = useState("EUR");
  const [rate, setRate] = useState("");
  const [effectiveOn, setEffectiveOn] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getFxPolicy()
      .then((found) => {
        if (!live) return;
        setPolicy(found);
        setCurrency(found.reporting_currency ?? "");
      })
      .catch((err) => {
        if (live) setError(formatApiError(err).guidance);
      });
    return () => {
      live = false;
    };
  }, []);

  async function saveCurrency(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const saved = await saveFxPolicy({
        reporting_currency: currency.trim() ? currency.trim().toUpperCase() : null,
        expected_version: policy?.version ?? 0,
      });
      setPolicy(saved);
      setMessage(copy.viewSaved);
    } catch (err) {
      setError(formatApiError(err).guidance);
    }
  }

  async function addRate(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await appendFxRate({
        from_currency: fromCurrency,
        to_currency: toCurrency,
        rate,
        effective_on: effectiveOn,
      });
      const found = await getFxPolicy();
      setPolicy(found);
      setRate("");
      setMessage(copy.viewSaved);
    } catch (err) {
      setError(formatApiError(err).guidance);
    }
  }

  async function clearCurrency() {
    setError(null);
    setCurrency("");
    try {
      const saved = await saveFxPolicy({
        reporting_currency: null,
        expected_version: policy?.version ?? 0,
      });
      setPolicy(saved);
      setMessage(copy.viewSaved);
    } catch (err) {
      setError(formatApiError(err).guidance);
    }
  }

  async function downloadConfig() {
    setError(null);
    try {
      const file = await exportInsightsConfig();
      const blob = new Blob([JSON.stringify(file, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "insights-configuration.json";
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(formatApiError(err).guidance);
    }
  }

  async function onImport(file: File) {
    setError(null);
    let parsed: ConfigTemplate;
    try {
      parsed = JSON.parse(await file.text()) as ConfigTemplate;
    } catch {
      setError(copy.configInvalid);
      return;
    }
    const result = await importInsightsConfig(parsed);
    setMessage(copy.configImported.replace("{n}", String(result.applied)));
  }

  return (
    <section id="insights-phase7" className="space-y-4" data-testid="insights-phase7">
      <h2 className="text-lg font-semibold tracking-tight">{copy.reportingCurrency}</h2>
      <p className="text-sm text-ink-muted max-w-3xl">{copy.configTemplateHint}</p>
      {error ? (
        <FocusAlert focusKey={error} className="text-sm text-warn font-medium">
          {error}
        </FocusAlert>
      ) : null}
      {message ? <p className="vp-success text-sm">{message}</p> : null}
      <form onSubmit={(event) => void saveCurrency(event)} className="flex flex-wrap items-end gap-3">
        <label className="space-y-1">
          <span className="block text-sm font-medium">{copy.reportingCurrency}</span>
          <input value={currency} onChange={(event) => setCurrency(event.target.value)} maxLength={3} className={fieldClass} />
        </label>
        <button type="submit" className="min-h-10 px-3 text-sm">
          {copy.fxSave}
        </button>
        <button
          type="button"
          className="min-h-10 border border-line px-3 text-sm"
          onClick={() => void clearCurrency()}
        >
          {copy.fxClear}
        </button>
      </form>
      <form onSubmit={(event) => void addRate(event)} className="grid gap-3 sm:grid-cols-5 sm:items-end">
        <label>
          <span className="block text-sm font-medium">{copy.fxFrom}</span>
          <input value={fromCurrency} onChange={(event) => setFromCurrency(event.target.value)} className={fieldClass} />
        </label>
        <label>
          <span className="block text-sm font-medium">{copy.fxTo}</span>
          <input value={toCurrency} onChange={(event) => setToCurrency(event.target.value)} className={fieldClass} />
        </label>
        <label>
          <span className="block text-sm font-medium">{copy.fxRate}</span>
          <input value={rate} onChange={(event) => setRate(event.target.value)} inputMode="decimal" className={fieldClass} required />
        </label>
        <label>
          <span className="block text-sm font-medium">{copy.fxEffective}</span>
          <input type="date" value={effectiveOn} onChange={(event) => setEffectiveOn(event.target.value)} className={fieldClass} required />
        </label>
        <button type="submit" className="min-h-10 px-3 text-sm">
          {copy.fxAdd}
        </button>
      </form>
      {policy && policy.rates.length > 0 ? (
        <ul className="text-sm space-y-1">
          {policy.rates.map((row) => (
            <li key={row.id}>
              {row.effective_on}: {row.from_currency} → {row.to_currency} × {row.rate}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="flex flex-wrap gap-3">
        <button type="button" className="min-h-10 border border-line px-3 text-sm" onClick={() => void downloadConfig()}>
          {copy.configExport}
        </button>
        <label className="min-h-10 border border-line px-3 text-sm inline-flex items-center">
          {copy.configImport}
          <input
            type="file"
            accept="application/json"
            className="sr-only"
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (file) void onImport(file).catch((err) => setError(formatApiError(err).guidance));
            }}
          />
        </label>
      </div>
    </section>
  );
}
