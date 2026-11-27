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

const fieldClass = "vp-input mt-1 w-full text-sm";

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
    <section id="insights-phase7" className="vp-insights-admin__section" data-testid="insights-phase7">
      <header className="vp-insights-admin__section-head">
        <h2>{copy.reportingCurrency}</h2>
        <p>{copy.configTemplateHint}</p>
      </header>
      {error ? (
        <FocusAlert focusKey={error} className="text-sm text-warn font-medium">
          {error}
        </FocusAlert>
      ) : null}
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
            <button type="submit" className="vp-btn-primary px-3 text-sm">
              {copy.fxSave}
            </button>
            <button
              type="button"
              className="vp-btn-ghost border border-line px-3 text-sm"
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
            <button type="submit" className="vp-btn-primary px-3 text-sm">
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
            className="vp-btn-ghost border border-line px-3 text-sm"
            onClick={() => void downloadConfig()}
          >
            {copy.configExport}
          </button>
          <label className="vp-btn-ghost border border-line px-3 text-sm inline-flex items-center cursor-pointer">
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
      </div>
    </section>
  );
}
