"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { LOCALES, LOCALE_LABELS, type Locale } from "@/i18n/locales";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { hasTenantAdmin } from "@/lib/acl";
import type {
  TenantSettings,
  TrackingGranularity,
  TrackingToleranceMode,
} from "@/lib/types";

type ModuleFlag =
  | "pen_bin_hierarchy_enabled"
  | "compliance_module_enabled"
  | "replenishment_module_enabled"
  | "transfers_module_enabled"
  | "ledger_module_enabled"
  | "feed_mill_module_enabled";

const MODULE_TOGGLES: readonly {
  flag: ModuleFlag;
  labelKey:
    | "penBinToggle"
    | "complianceModuleToggle"
    | "replenishmentModuleToggle"
    | "transfersModuleToggle"
    | "ledgerModuleToggle"
    | "feedMillModuleToggle";
  helpKey:
    | "penBinToggleHelp"
    | "complianceModuleToggleHelp"
    | "replenishmentModuleToggleHelp"
    | "transfersModuleToggleHelp"
    | "ledgerModuleToggleHelp"
    | "feedMillModuleToggleHelp";
}[] = [
  {
    flag: "pen_bin_hierarchy_enabled",
    labelKey: "penBinToggle",
    helpKey: "penBinToggleHelp",
  },
  {
    flag: "compliance_module_enabled",
    labelKey: "complianceModuleToggle",
    helpKey: "complianceModuleToggleHelp",
  },
  {
    flag: "replenishment_module_enabled",
    labelKey: "replenishmentModuleToggle",
    helpKey: "replenishmentModuleToggleHelp",
  },
  {
    flag: "transfers_module_enabled",
    labelKey: "transfersModuleToggle",
    helpKey: "transfersModuleToggleHelp",
  },
  {
    flag: "ledger_module_enabled",
    labelKey: "ledgerModuleToggle",
    helpKey: "ledgerModuleToggleHelp",
  },
  {
    flag: "feed_mill_module_enabled",
    labelKey: "feedMillModuleToggle",
    helpKey: "feedMillModuleToggleHelp",
  },
];

export default function AdminConsolePage() {
  const { auth, settings, refreshSettings } = useSelectedBin();
  const t = useMessages();
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [trackingGranularity, setTrackingGranularity] = useState<TrackingGranularity>(
    settings.tracking_granularity,
  );
  const [trackingLookback, setTrackingLookback] = useState(
    String(settings.tracking_lookback_periods),
  );
  const [trackingMode, setTrackingMode] = useState<TrackingToleranceMode>(
    settings.tracking_tolerance_mode,
  );
  const [trackingValue, setTrackingValue] = useState(settings.tracking_tolerance_value);

  if (!hasTenantAdmin(auth)) {
    return (
      <div className="max-w-xl">
        <ErrorPanel
          title={t.admin.accessDeniedTitle}
          guidance={t.admin.accessDeniedGuidance}
        />
      </div>
    );
  }

  async function patchSetting(flag: ModuleFlag, enabled: boolean) {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await apiFetch<TenantSettings>("tenant/settings", {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: { [flag]: enabled },
      });
      await refreshSettings();
      setMessage(t.admin.settingsSaved);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function patchDefaultLocale(locale: Locale) {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await apiFetch<TenantSettings>("tenant/settings", {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: { default_locale: locale },
      });
      await refreshSettings();
      setMessage(t.admin.settingsSaved);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function saveTrackingWindow(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const next = await apiFetch<TenantSettings>("tenant/settings", {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: {
          tracking_granularity: trackingGranularity,
          tracking_lookback_periods: Number(trackingLookback) || 3,
          tracking_tolerance_mode: trackingMode,
          tracking_tolerance_value: trackingValue.trim() || "0",
        },
      });
      await refreshSettings();
      setTrackingGranularity(next.tracking_granularity);
      setTrackingLookback(String(next.tracking_lookback_periods));
      setTrackingMode(next.tracking_tolerance_mode);
      setTrackingValue(next.tracking_tolerance_value);
      setMessage(t.admin.settingsSaved);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6 w-full min-w-0">
      <header>
        <h2 className="text-3xl font-bold tracking-tight">{t.admin.consoleTitle}</h2>
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{t.admin.consoleSubtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <section className="vp-panel text-sm space-y-4">
        <p className="font-medium">{t.admin.settingsTitle}</p>
        <label className="block space-y-1">
          <span className="font-medium">{t.admin.defaultLocaleLabel}</span>
          <select
            className="w-full border border-line px-2.5 py-2"
            value={settings.default_locale}
            disabled={busy}
            onChange={(event) => void patchDefaultLocale(event.target.value as Locale)}
          >
            {LOCALES.map((locale) => (
              <option key={locale} value={locale}>
                {LOCALE_LABELS[locale]}
              </option>
            ))}
          </select>
          <span className="text-xs text-ink-muted">{t.admin.defaultLocaleHelp}</span>
        </label>
        {MODULE_TOGGLES.map((item) => (
          <label key={item.flag} className="flex items-start gap-3">
            <input
              type="checkbox"
              className="mt-1"
              checked={settings[item.flag]}
              disabled={busy}
              onChange={(event) => void patchSetting(item.flag, event.target.checked)}
            />
            <span>
              <span className="font-medium block">{t.admin[item.labelKey]}</span>
              <span className="text-ink-muted">{t.admin[item.helpKey]}</span>
            </span>
          </label>
        ))}
      </section>

      <form onSubmit={saveTrackingWindow} className="vp-panel text-sm space-y-4">
        <div>
          <p className="font-medium">{t.admin.trackingTitle}</p>
          <p className="text-ink-muted mt-1">{t.admin.trackingHelp}</p>
        </div>
        <label className="block space-y-1">
          <span className="font-medium">{t.admin.trackingGranularityLabel}</span>
          <select
            className="w-full border border-line px-2.5 py-2"
            value={trackingGranularity}
            disabled={busy}
            onChange={(e) => setTrackingGranularity(e.target.value as TrackingGranularity)}
          >
            <option value="month">{t.admin.trackingMonth}</option>
            <option value="week">{t.admin.trackingWeek}</option>
          </select>
        </label>
        <label className="block space-y-1">
          <span className="font-medium">{t.admin.trackingLookbackLabel}</span>
          <input
            type="number"
            min="1"
            max="24"
            step="1"
            className="w-full border border-line px-2.5 py-2"
            value={trackingLookback}
            disabled={busy}
            onChange={(e) => setTrackingLookback(e.target.value)}
          />
          <span className="text-xs text-ink-muted">{t.admin.trackingLookbackHelp}</span>
        </label>
        <label className="block space-y-1">
          <span className="font-medium">{t.admin.trackingToleranceModeLabel}</span>
          <select
            className="w-full border border-line px-2.5 py-2"
            value={trackingMode}
            disabled={busy}
            onChange={(e) => setTrackingMode(e.target.value as TrackingToleranceMode)}
          >
            <option value="percent">{t.admin.trackingModePercent}</option>
            <option value="stddev">{t.admin.trackingModeStddev}</option>
          </select>
        </label>
        <label className="block space-y-1">
          <span className="font-medium">{t.admin.trackingToleranceValueLabel}</span>
          <input
            type="number"
            min="0"
            step="any"
            className="w-full border border-line px-2.5 py-2"
            value={trackingValue}
            disabled={busy}
            onChange={(e) => setTrackingValue(e.target.value)}
          />
          <span className="text-xs text-ink-muted">{t.admin.trackingToleranceValueHelp}</span>
        </label>
        <button
          type="submit"
          disabled={busy}
          className="bg-teal text-surface-raised disabled:opacity-40 px-4 py-2"
        >
          {t.admin.trackingSave}
        </button>
      </form>

      <section className="vp-panel text-sm space-y-2">
        <p className="font-medium">{t.admin.aclTitle}</p>
        <p className="text-ink-muted">{t.admin.aclBody}</p>
        <p className="code text-xs text-ink-muted">
          tenant_id={auth.tenant_id} · user_id={auth.user_id}
        </p>
      </section>

      <section className="vp-panel text-sm">
        <p className="font-medium mb-2">{t.admin.yourGrants}</p>
        <ul className="space-y-1">
          {auth.site_role_grants.map((g) => (
            <li key={`${g.site_id}-${g.role_code}`} className="code text-xs">
              {g.role_code} @ {g.site_id}
            </li>
          ))}
        </ul>
      </section>

      <div className="flex flex-wrap gap-3">
        <Link
          href="/admin/users"
          className="inline-block bg-teal text-surface-raised px-4 py-2 text-sm"
        >
          {t.admin.openUsers}
        </Link>
        <Link
          href="/admin/uom"
          className="inline-block border border-line px-4 py-2 text-sm hover:bg-block-soft"
        >
          {t.admin.openUom}
        </Link>
        <Link
          href="/admin/grants"
          className="inline-block border border-line px-4 py-2 text-sm hover:bg-block-soft"
        >
          {t.admin.openGrants}
        </Link>
      </div>
    </div>
  );
}
