"use client";

import Link from "next/link";
import { FormEvent, useState, type ReactNode } from "react";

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
  | "feed_mill_module_enabled"
  | "fefo_consume_enabled";

const MODULE_TOGGLES: readonly {
  flag: ModuleFlag;
  labelKey:
    | "penBinToggle"
    | "complianceModuleToggle"
    | "replenishmentModuleToggle"
    | "transfersModuleToggle"
    | "ledgerModuleToggle"
    | "feedMillModuleToggle"
    | "fefoConsumeToggle";
  helpKey:
    | "penBinToggleHelp"
    | "complianceModuleToggleHelp"
    | "replenishmentModuleToggleHelp"
    | "transfersModuleToggleHelp"
    | "ledgerModuleToggleHelp"
    | "feedMillModuleToggleHelp"
    | "fefoConsumeToggleHelp";
}[] = [
  // Keep in sync with NAV_ITEMS order in WorkbenchShell.tsx (skip items with no toggle).
  {
    flag: "pen_bin_hierarchy_enabled",
    labelKey: "penBinToggle",
    helpKey: "penBinToggleHelp",
  },
  {
    flag: "fefo_consume_enabled",
    labelKey: "fefoConsumeToggle",
    helpKey: "fefoConsumeToggleHelp",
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
    flag: "replenishment_module_enabled",
    labelKey: "replenishmentModuleToggle",
    helpKey: "replenishmentModuleToggleHelp",
  },
  {
    flag: "compliance_module_enabled",
    labelKey: "complianceModuleToggle",
    helpKey: "complianceModuleToggleHelp",
  },
  {
    flag: "feed_mill_module_enabled",
    labelKey: "feedMillModuleToggle",
    helpKey: "feedMillModuleToggleHelp",
  },
];

function TileSection({
  title,
  help,
  children,
}: {
  title: string;
  help?: string;
  children: ReactNode;
}) {
  return (
    <section className="space-y-3">
      <div>
        <h3 className="text-lg font-semibold tracking-tight">{title}</h3>
        {help ? <p className="text-sm text-ink-muted mt-1 max-w-3xl">{help}</p> : null}
      </div>
      {children}
    </section>
  );
}

function Tile({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={`vp-panel text-sm h-full ${className}`}>{children}</div>;
}

export default function AdminConsolePage() {
  const { auth, settings, sites, refreshSettings } = useSelectedBin();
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

  const manageLinks = [
    {
      href: "/admin/users",
      label: t.admin.openUsers,
      help: t.admin.openUsersHelp,
      primary: true,
    },
    {
      href: "/admin/uom",
      label: t.admin.openUom,
      help: t.admin.openUomHelp,
      primary: false,
    },
    {
      href: "/admin/grants",
      label: t.admin.openGrants,
      help: t.admin.openGrantsHelp,
      primary: false,
    },
  ] as const;

  function roleLabel(code: string): string {
    switch (code) {
      case "tenant_admin":
        return t.admin.roleTenantAdmin;
      case "inventory_manager":
        return t.admin.roleInventoryManager;
      case "approver":
        return t.admin.roleApprover;
      case "veterinarian":
        return t.admin.roleVeterinarian;
      default:
        return code;
    }
  }

  function siteLabel(siteId: string): string {
    const site = sites.find((row) => row.id === siteId);
    if (!site) return siteId.slice(0, 8);
    return site.name || site.code;
  }

  const roleChips = auth.site_role_grants.map((grant) => {
    const role = roleLabel(grant.role_code);
    const label =
      grant.role_code === "tenant_admin"
        ? t.admin.roleTenantWide.replace("{role}", role)
        : t.admin.roleAtSite
            .replace("{role}", role)
            .replace("{site}", siteLabel(grant.site_id));
    return {
      key: `${grant.site_id}-${grant.role_code}`,
      label,
    };
  });

  return (
    <div className="space-y-8 w-full min-w-0">
      <header className="space-y-3">
        <div>
          <h2 className="text-3xl font-bold tracking-tight">{t.admin.consoleTitle}</h2>
          <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">
            {t.admin.consoleSubtitle}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-ink-muted">{t.admin.signedInAs}</span>
          <span className="font-medium">{auth.email}</span>
          {roleChips.length === 0 ? (
            <span className="text-xs text-ink-muted">{t.admin.yourGrantsEmpty}</span>
          ) : (
            roleChips.map((chip) => (
              <span
                key={chip.key}
                className="inline-flex items-center border border-line bg-surface-raised px-2.5 py-1 text-xs"
              >
                {chip.label}
              </span>
            ))
          )}
        </div>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <TileSection title={t.admin.manageTitle} help={t.admin.manageHelp}>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {manageLinks.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`vp-panel text-sm h-full block transition-colors hover:bg-block-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal ${
                item.primary ? "border-teal/40" : ""
              }`}
            >
              <span className="font-medium block">{item.label}</span>
              <span className="text-ink-muted mt-1 block">{item.help}</span>
            </Link>
          ))}
        </div>
      </TileSection>

      <TileSection title={t.admin.preferencesTitle}>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <Tile>
            <label className="block space-y-2">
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
              <span className="text-xs text-ink-muted block">{t.admin.defaultLocaleHelp}</span>
            </label>
          </Tile>
        </div>
      </TileSection>

      <TileSection title={t.admin.modulesTitle} help={t.admin.modulesHelp}>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {MODULE_TOGGLES.map((item) => {
            const enabled =
              item.flag === "fefo_consume_enabled"
                ? settings.fefo_consume_enabled !== false
                : settings[item.flag];
            return (
              <Tile key={item.flag}>
                <label className="flex items-start gap-3 h-full cursor-pointer">
                  <input
                    type="checkbox"
                    className="mt-1 shrink-0"
                    checked={enabled}
                    disabled={busy}
                    onChange={(event) => void patchSetting(item.flag, event.target.checked)}
                  />
                  <span className="min-w-0">
                    <span className="font-medium block">{t.admin[item.labelKey]}</span>
                    <span className="text-ink-muted text-xs leading-relaxed block mt-1">
                      {t.admin[item.helpKey]}
                    </span>
                  </span>
                </label>
              </Tile>
            );
          })}
        </div>
      </TileSection>

      <TileSection title={t.admin.trackingTitle} help={t.admin.trackingHelp}>
        <form onSubmit={saveTrackingWindow} className="grid gap-3 lg:grid-cols-2">
          <Tile className="space-y-3">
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
          </Tile>
          <Tile className="space-y-3">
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
          </Tile>
        </form>
      </TileSection>
    </div>
  );
}
