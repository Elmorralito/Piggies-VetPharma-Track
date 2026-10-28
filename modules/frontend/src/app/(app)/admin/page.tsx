"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState, type ReactNode } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { LOCALES, LOCALE_LABELS, type Locale } from "@/i18n/locales";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { hasTenantAdmin } from "@/lib/acl";
import type {
  TenantSettings,
  TrackingGranularity,
  TrackingToleranceMode,
} from "@/lib/types";

type ModuleFlag =
  | "allow_access_requests"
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
    | "accessRequestsToggle"
    | "penBinToggle"
    | "complianceModuleToggle"
    | "replenishmentModuleToggle"
    | "transfersModuleToggle"
    | "ledgerModuleToggle"
    | "feedMillModuleToggle"
    | "fefoConsumeToggle";
  helpKey:
    | "accessRequestsToggleHelp"
    | "penBinToggleHelp"
    | "complianceModuleToggleHelp"
    | "replenishmentModuleToggleHelp"
    | "transfersModuleToggleHelp"
    | "ledgerModuleToggleHelp"
    | "feedMillModuleToggleHelp"
    | "fefoConsumeToggleHelp";
}[] = [
  {
    flag: "allow_access_requests",
    labelKey: "accessRequestsToggle",
    helpKey: "accessRequestsToggleHelp",
  },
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
  const [pendingAccessRequests, setPendingAccessRequests] = useState(0);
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

  useEffect(() => {
    setTrackingGranularity(settings.tracking_granularity);
    setTrackingLookback(String(settings.tracking_lookback_periods));
    setTrackingMode(settings.tracking_tolerance_mode);
    setTrackingValue(settings.tracking_tolerance_value);
  }, [
    settings.tracking_granularity,
    settings.tracking_lookback_periods,
    settings.tracking_tolerance_mode,
    settings.tracking_tolerance_value,
  ]);

  useEffect(() => {
    if (!hasTenantAdmin(auth)) {
      setPendingAccessRequests(0);
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const body = await apiFetch<{ items: unknown[] }>("admin/access-requests");
        if (!cancelled) setPendingAccessRequests(body.items?.length ?? 0);
      } catch {
        if (!cancelled) setPendingAccessRequests(0);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [auth]);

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

  async function patchSessionIdle(minutes: number) {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await apiFetch<TenantSettings>("tenant/settings", {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: { session_idle_timeout_minutes: minutes },
      });
      await refreshSettings();
      setMessage(t.admin.sessionIdleSaved);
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
      href: "/admin/access-requests",
      label: t.admin.openAccessRequests,
      help: t.admin.openAccessRequestsHelp,
      primary: false,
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
      case "procurement_requests":
        return t.admin.rolePurchaseRequests;
      case "procurement_orders":
        return t.admin.rolePurchaseOrders;
      case "procurement_receive":
        return t.admin.roleReceiveAtSite;
      default:
        return code;
    }
  }

  function siteLabel(siteId: string): string {
    const site = sites.find((row) => row.id === siteId);
    if (!site) return siteId.slice(0, 8);
    return site.name || site.code;
  }

  const roleCards = auth.site_role_grants.map((grant) => {
    const isTenantWide = grant.role_code === "tenant_admin";
    return {
      key: `${grant.site_id}-${grant.role_code}`,
      role: roleLabel(grant.role_code),
      scope: isTenantWide ? t.admin.accessScopeTenant : t.admin.accessScopeSite,
      where: isTenantWide ? null : siteLabel(grant.site_id),
      isTenantWide,
    };
  });

  return (
    <div className="space-y-8 w-full min-w-0">
      <header>
        <ModuleTitle title={t.admin.consoleTitle} helpSlug="admin" helpAnchor="console" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">
          {t.admin.consoleSubtitle}
        </p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      <TileSection title={t.admin.accessSectionTitle} help={t.admin.accessSectionHelp}>
        <div className="grid gap-3 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
          <Tile className="space-y-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div>
                <p className="text-xs uppercase tracking-wide text-ink-muted">
                  {t.admin.signedInAs}
                </p>
                <p className="font-medium mt-0.5">{auth.email}</p>
              </div>
              <Link
                href="/admin/grants"
                className="text-sm text-teal underline underline-offset-2 hover:text-teal-deep"
              >
                {t.admin.accessManageCta}
              </Link>
            </div>
            <p className="text-xs text-ink-muted">{t.admin.yourGrantsHelp}</p>
            {roleCards.length === 0 ? (
              <p className="text-sm text-ink-muted">{t.admin.yourGrantsEmpty}</p>
            ) : (
              <ul className="grid gap-2 sm:grid-cols-2">
                {roleCards.map((card) => (
                  <li
                    key={card.key}
                    className={`rounded border px-3 py-2.5 ${
                      card.isTenantWide
                        ? "border-teal/35 bg-teal-soft/40"
                        : "border-line bg-surface-raised"
                    }`}
                  >
                    <p className="font-medium text-sm">{card.role}</p>
                    <p className="text-xs text-ink-muted mt-1">
                      {card.where ? (
                        <>
                          <span className="text-ink">{card.where}</span>
                          <span aria-hidden="true"> · </span>
                          {card.scope}
                        </>
                      ) : (
                        card.scope
                      )}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Tile>

          <Tile className="space-y-3">
            <p className="font-medium">{t.admin.aclTitle}</p>
            <dl className="space-y-3">
              <div className="border-l-2 border-line pl-3">
                <dt className="text-sm font-medium">{t.admin.accessSiteRolesLabel}</dt>
                <dd className="text-xs text-ink-muted mt-1 leading-relaxed">
                  {t.admin.accessSiteRolesBody}
                </dd>
              </div>
              <div className="border-l-2 border-teal pl-3">
                <dt className="text-sm font-medium">{t.admin.accessTenantAdminLabel}</dt>
                <dd className="text-xs text-ink-muted mt-1 leading-relaxed">
                  {t.admin.accessTenantAdminBody}
                </dd>
              </div>
            </dl>
          </Tile>
        </div>
      </TileSection>

      <TileSection title={t.admin.manageTitle} help={t.admin.manageHelp}>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {manageLinks.map((item) => {
            const showBadge =
              item.href === "/admin/access-requests" && pendingAccessRequests > 0;
            const badgeCount =
              pendingAccessRequests > 99 ? "99+" : String(pendingAccessRequests);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`vp-panel vp-tile-link text-sm h-full block ${
                  item.primary ? "border-teal/40" : ""
                } ${showBadge ? "border-teal/50" : ""}`}
              >
                <span className="flex items-start justify-between gap-3">
                  <span className="font-medium">{item.label}</span>
                  {showBadge ? (
                    <span
                      className="shrink-0 inline-flex min-w-[1.35rem] items-center justify-center rounded-sm bg-teal px-1.5 py-0.5 text-xs font-semibold text-surface-raised"
                      aria-label={t.admin.accessRequestsPendingBadge.replace(
                        "{count}",
                        badgeCount,
                      )}
                    >
                      {badgeCount}
                    </span>
                  ) : null}
                </span>
                <span className="text-ink-muted mt-1 block">{item.help}</span>
              </Link>
            );
          })}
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
          <Tile>
            <label className="block space-y-2">
              <span className="font-medium">{t.admin.sessionIdleLabel}</span>
              <input
                type="number"
                min={5}
                max={240}
                step={1}
                className="w-full border border-line px-2.5 py-2"
                value={settings.session_idle_timeout_minutes ?? 15}
                disabled={busy}
                onChange={(event) => {
                  const next = Number(event.target.value);
                  if (!Number.isFinite(next)) return;
                  // Defer PATCH until blur/Enter via onBlur to avoid flooding.
                  event.currentTarget.dataset.pending = String(next);
                }}
                onBlur={(event) => {
                  const raw = event.currentTarget.dataset.pending ?? event.currentTarget.value;
                  const next = Math.min(240, Math.max(5, Math.trunc(Number(raw) || 15)));
                  if (next === settings.session_idle_timeout_minutes) return;
                  void patchSessionIdle(next);
                }}
              />
              <span className="text-xs text-ink-muted block">{t.admin.sessionIdleHelp}</span>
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
        <form onSubmit={saveTrackingWindow}>
          <Tile className="space-y-5">
            <div className="grid gap-4 sm:grid-cols-2">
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
            </div>
            <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
              <button
                type="submit"
                disabled={busy}
                className="bg-teal text-surface-raised disabled:opacity-40 px-4 py-2"
              >
                {t.admin.trackingSave}
              </button>
            </div>
          </Tile>
        </form>
      </TileSection>
    </div>
  );
}
