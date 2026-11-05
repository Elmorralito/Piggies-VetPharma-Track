"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState, type ReactNode } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { DetailDialog } from "@/components/DetailDialog";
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
  | "consume_module_enabled"
  | "procurement_requests_enabled"
  | "procurement_orders_enabled"
  | "procurement_receive_enabled"
  | "fefo_consume_enabled";

type ToggleLabelKey =
  | "accessRequestsToggle"
  | "penBinToggle"
  | "complianceModuleToggle"
  | "replenishmentModuleToggle"
  | "transfersModuleToggle"
  | "ledgerModuleToggle"
  | "feedMillModuleToggle"
  | "consumeModuleToggle"
  | "procurementModuleToggle"
  | "procurementRequestsToggle"
  | "procurementOrdersToggle"
  | "procurementReceiveToggle"
  | "fefoConsumeToggle";

type ToggleHelpKey =
  | "accessRequestsToggleHelp"
  | "penBinToggleHelp"
  | "complianceModuleToggleHelp"
  | "replenishmentModuleToggleHelp"
  | "transfersModuleToggleHelp"
  | "ledgerModuleToggleHelp"
  | "feedMillModuleToggleHelp"
  | "consumeModuleToggleHelp"
  | "procurementModuleToggleHelp"
  | "procurementRequestsToggleHelp"
  | "procurementOrdersToggleHelp"
  | "procurementReceiveToggleHelp"
  | "fefoConsumeToggleHelp";

type ModuleEntry =
  | {
      id: ModuleFlag;
      kind: "toggle";
      flag: ModuleFlag;
      labelKey: ToggleLabelKey;
      helpKey: ToggleHelpKey;
      manageHref?: "/admin/access-requests";
    }
  | {
      id: "balance_window";
      kind: "balance";
      labelKey: "trackingTitle";
      helpKey: "trackingHelp";
    }
  | {
      id: "inventory_counts";
      kind: "counts";
      labelKey: "countsPolicyTitle";
      helpKey: "countsPolicyHelp";
    }
  | {
      id: "procurement";
      kind: "procurement";
      labelKey: "procurementModuleToggle";
      helpKey: "procurementModuleToggleHelp";
    };

/** Keep toggle order aligned with NAV_MODULES (skip items with no org flag). */
const MODULE_ENTRIES: readonly ModuleEntry[] = [
  {
    id: "allow_access_requests",
    kind: "toggle",
    flag: "allow_access_requests",
    labelKey: "accessRequestsToggle",
    helpKey: "accessRequestsToggleHelp",
    manageHref: "/admin/access-requests",
  },
  {
    id: "pen_bin_hierarchy_enabled",
    kind: "toggle",
    flag: "pen_bin_hierarchy_enabled",
    labelKey: "penBinToggle",
    helpKey: "penBinToggleHelp",
  },
  {
    id: "consume_module_enabled",
    kind: "toggle",
    flag: "consume_module_enabled",
    labelKey: "consumeModuleToggle",
    helpKey: "consumeModuleToggleHelp",
  },
  {
    id: "fefo_consume_enabled",
    kind: "toggle",
    flag: "fefo_consume_enabled",
    labelKey: "fefoConsumeToggle",
    helpKey: "fefoConsumeToggleHelp",
  },
  {
    id: "transfers_module_enabled",
    kind: "toggle",
    flag: "transfers_module_enabled",
    labelKey: "transfersModuleToggle",
    helpKey: "transfersModuleToggleHelp",
  },
  {
    id: "ledger_module_enabled",
    kind: "toggle",
    flag: "ledger_module_enabled",
    labelKey: "ledgerModuleToggle",
    helpKey: "ledgerModuleToggleHelp",
  },
  {
    id: "replenishment_module_enabled",
    kind: "toggle",
    flag: "replenishment_module_enabled",
    labelKey: "replenishmentModuleToggle",
    helpKey: "replenishmentModuleToggleHelp",
  },
  {
    id: "procurement",
    kind: "procurement",
    labelKey: "procurementModuleToggle",
    helpKey: "procurementModuleToggleHelp",
  },
  {
    id: "compliance_module_enabled",
    kind: "toggle",
    flag: "compliance_module_enabled",
    labelKey: "complianceModuleToggle",
    helpKey: "complianceModuleToggleHelp",
  },
  {
    id: "feed_mill_module_enabled",
    kind: "toggle",
    flag: "feed_mill_module_enabled",
    labelKey: "feedMillModuleToggle",
    helpKey: "feedMillModuleToggleHelp",
  },
  {
    id: "inventory_counts",
    kind: "counts",
    labelKey: "countsPolicyTitle",
    helpKey: "countsPolicyHelp",
  },
];

const BALANCE_ENTRY = {
  id: "balance_window",
  kind: "balance",
  labelKey: "trackingTitle",
  helpKey: "trackingHelp",
} as const satisfies Extract<ModuleEntry, { kind: "balance" }>;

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
  return <div className={`vp-tile text-sm h-full ${className}`}>{children}</div>;
}

export default function AdminConsolePage() {
  const { auth, settings, refreshSettings } = useSelectedBin();
  const t = useMessages();
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [pendingAccessRequests, setPendingAccessRequests] = useState(0);
  const [configModuleId, setConfigModuleId] = useState<ModuleEntry["id"] | null>(null);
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
  const [countVariance, setCountVariance] = useState(settings.count_variance_tolerance);
  const [countApproverThreshold, setCountApproverThreshold] = useState(
    settings.count_approver_threshold ?? "",
  );
  const [countStaleDays, setCountStaleDays] = useState(String(settings.count_stale_days));
  const [sessionIdleDraft, setSessionIdleDraft] = useState(
    String(settings.session_idle_timeout_minutes ?? 15),
  );
  const [ivaRate, setIvaRate] = useState(settings.receipt_iva_rate_percent ?? "19");
  const [retentionRate, setRetentionRate] = useState(settings.receipt_retention_rate_percent ?? "0");
  const [otherDeductionRate, setOtherDeductionRate] = useState(
    settings.receipt_other_deduction_rate_percent ?? "0",
  );

  useEffect(() => {
    setTrackingGranularity(settings.tracking_granularity);
    setTrackingLookback(String(settings.tracking_lookback_periods));
    setTrackingMode(settings.tracking_tolerance_mode);
    setTrackingValue(settings.tracking_tolerance_value);
    setCountVariance(settings.count_variance_tolerance);
    setCountApproverThreshold(settings.count_approver_threshold ?? "");
    setCountStaleDays(String(settings.count_stale_days));
    setSessionIdleDraft(String(settings.session_idle_timeout_minutes ?? 15));
    setIvaRate(settings.receipt_iva_rate_percent ?? "19");
    setRetentionRate(settings.receipt_retention_rate_percent ?? "0");
    setOtherDeductionRate(settings.receipt_other_deduction_rate_percent ?? "0");
  }, [
    settings.tracking_granularity,
    settings.tracking_lookback_periods,
    settings.tracking_tolerance_mode,
    settings.tracking_tolerance_value,
    settings.count_variance_tolerance,
    settings.count_approver_threshold,
    settings.count_stale_days,
    settings.session_idle_timeout_minutes,
    settings.receipt_iva_rate_percent,
    settings.receipt_retention_rate_percent,
    settings.receipt_other_deduction_rate_percent,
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

  async function patchSetting(flag: ModuleFlag, enabled: boolean, label: string) {
    if (!enabled) {
      const ok = window.confirm(
        t.admin.moduleDisableConfirm.replace("{label}", label),
      );
      if (!ok) return;
    }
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

  async function saveCountPolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const threshold = countApproverThreshold.trim();
      const next = await apiFetch<TenantSettings>("tenant/settings", {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: {
          count_variance_tolerance: countVariance.trim() || "0",
          count_stale_days: Math.min(365, Math.max(1, Math.trunc(Number(countStaleDays) || 7))),
          ...(threshold
            ? { count_approver_threshold: threshold }
            : { clear_count_approver_threshold: true }),
        },
      });
      await refreshSettings();
      setCountVariance(next.count_variance_tolerance);
      setCountApproverThreshold(next.count_approver_threshold ?? "");
      setCountStaleDays(String(next.count_stale_days));
      setMessage(t.admin.settingsSaved);
      setConfigModuleId(null);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  function isToggleEnabled(flag: ModuleFlag): boolean {
    if (flag === "fefo_consume_enabled") return settings.fefo_consume_enabled !== false;
    return settings[flag];
  }

  const activeModule =
    (configModuleId === BALANCE_ENTRY.id
      ? BALANCE_ENTRY
      : MODULE_ENTRIES.find((entry) => entry.id === configModuleId)) ?? null;

  const manageLinks = [
    {
      href: "/admin/user-management",
      label: t.admin.openUserManagement,
      help: t.admin.openUserManagementHelp,
      primary: true,
      badge: "access-requests" as const,
    },
    {
      href: "/admin/uom",
      label: t.admin.openUom,
      help: t.admin.openUomHelp,
      primary: false,
      badge: null,
    },
    {
      href: "/admin/identifier-types",
      label: t.admin.openIdentifierTypes,
      help: t.admin.openIdentifierTypesHelp,
      primary: false,
      badge: null,
    },
    {
      href: "/admin/production-stages",
      label: t.admin.openProductionStages,
      help: t.admin.openProductionStagesHelp,
      primary: false,
      badge: null,
    },
  ] as const;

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

      <TileSection title={t.admin.manageTitle} help={t.admin.manageHelp}>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {manageLinks.map((item) => {
            const showBadge =
              item.badge === "access-requests" && pendingAccessRequests > 0;
            const badgeCount =
              pendingAccessRequests > 99 ? "99+" : String(pendingAccessRequests);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`vp-tile vp-tile-link text-sm h-full block ${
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

      <TileSection title={t.admin.preferencesTitle} help={t.admin.preferencesHelp}>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <label className="vp-tile text-sm h-full block">
            <span className="font-medium">{t.admin.defaultLocaleLabel}</span>
            <select
              className="mt-2 w-full border border-line px-2.5 py-2"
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
            <span className="text-ink-muted mt-1 block">{t.admin.defaultLocaleHelp}</span>
          </label>
          <label className="vp-tile text-sm h-full block">
            <span className="font-medium">{t.admin.sessionIdleLabel}</span>
            <input
              type="number"
              min={5}
              max={240}
              step={1}
              className="mt-2 w-full border border-line px-2.5 py-2"
              value={sessionIdleDraft}
              disabled={busy}
              onChange={(event) => setSessionIdleDraft(event.target.value)}
              onBlur={() => {
                const next = Math.min(
                  240,
                  Math.max(5, Math.trunc(Number(sessionIdleDraft) || 15)),
                );
                setSessionIdleDraft(String(next));
                if (next === (settings.session_idle_timeout_minutes ?? 15)) return;
                void patchSessionIdle(next);
              }}
              onKeyDown={(event) => {
                if (event.key !== "Enter") return;
                event.currentTarget.blur();
              }}
            />
            <span className="text-ink-muted mt-1 block">{t.admin.sessionIdleHelp}</span>
          </label>
          <button
            type="button"
            className="vp-tile vp-tile-link text-sm h-full text-left w-full"
            onClick={() => setConfigModuleId(BALANCE_ENTRY.id)}
          >
            <span className="font-medium">{t.admin.trackingTitle}</span>
            <span className="text-ink-muted mt-1 block">{t.admin.trackingHelp}</span>
          </button>
        </div>
      </TileSection>

      <TileSection title={t.admin.modulesTitle} help={t.admin.modulesHelp}>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {MODULE_ENTRIES.map((item) => {
            const procurementOn = [
              settings.procurement_requests_enabled !== false,
              settings.procurement_orders_enabled !== false,
              settings.procurement_receive_enabled !== false,
            ].filter(Boolean).length;
            const status =
              item.kind === "procurement"
                ? procurementOn === 3
                  ? t.admin.moduleOn
                  : procurementOn === 0
                    ? t.admin.moduleOff
                    : t.admin.modulePartial
                : item.kind === "toggle"
                  ? isToggleEnabled(item.flag)
                    ? t.admin.moduleOn
                    : t.admin.moduleOff
                  : t.admin.moduleConfigured;
            const statusOn =
              item.kind === "procurement"
                ? procurementOn > 0
                : item.kind === "toggle"
                  ? isToggleEnabled(item.flag)
                  : true;
            return (
              <button
                key={item.id}
                type="button"
                className="vp-tile vp-tile-link text-sm h-full text-left w-full"
                onClick={() => setConfigModuleId(item.id)}
              >
                <span className="flex items-start justify-between gap-3">
                  <span className="font-medium">{t.admin[item.labelKey]}</span>
                  <span
                    className={`shrink-0 text-xs font-medium px-1.5 py-0.5 rounded-sm ${
                      statusOn
                        ? "bg-teal-soft/70 text-teal-deep"
                        : "bg-surface text-ink-muted border border-line"
                    }`}
                  >
                    {status}
                  </span>
                </span>
                <span className="text-ink-muted text-xs leading-relaxed block mt-1.5">
                  {t.admin[item.helpKey]}
                </span>
              </button>
            );
          })}
        </div>
      </TileSection>

      <DetailDialog
        open={activeModule != null}
        title={activeModule ? t.admin[activeModule.labelKey] : ""}
        onClose={() => setConfigModuleId(null)}
        closeLabel={t.common.close}
        wide={activeModule?.kind === "procurement"}
      >
        {activeModule?.kind === "toggle" ? (
          <div className="space-y-4">
            <p className="text-sm text-ink-muted leading-relaxed">
              {t.admin[activeModule.helpKey]}
            </p>
            <label className="flex items-start gap-3 cursor-pointer">
              <input
                type="checkbox"
                className="mt-1 shrink-0"
                checked={isToggleEnabled(activeModule.flag)}
                disabled={busy}
                onChange={(event) =>
                  void patchSetting(
                    activeModule.flag,
                    event.target.checked,
                    t.admin[activeModule.labelKey],
                  )
                }
              />
              <span className="font-medium text-sm">{t.admin.moduleEnableLabel}</span>
            </label>
            {activeModule.manageHref ? (
              <Link
                href={activeModule.manageHref}
                className="inline-block text-sm text-teal underline underline-offset-2 hover:text-teal-deep"
                onClick={() => setConfigModuleId(null)}
              >
                {t.admin.moduleOpenManage}
              </Link>
            ) : null}
          </div>
        ) : null}

        {activeModule?.kind === "procurement" ? (
          <div className="space-y-4">
            <p className="text-sm text-ink-muted leading-relaxed">
              {t.admin.procurementModuleToggleHelp}
            </p>
            <div className="divide-y divide-line/70 border border-line/80">
              {(
                [
                  ["procurement_requests_enabled", "procurementRequestsToggle", "procurementRequestsToggleHelp"],
                  ["procurement_orders_enabled", "procurementOrdersToggle", "procurementOrdersToggleHelp"],
                  ["procurement_receive_enabled", "procurementReceiveToggle", "procurementReceiveToggleHelp"],
                ] as const
              ).map(([flag, labelKey, helpKey]) => (
                <label
                  key={flag}
                  className="flex cursor-pointer items-center justify-between gap-4 px-3 py-3 transition-colors hover:bg-teal-soft/40"
                >
                  <span className="min-w-0">
                    <span className="block text-sm font-medium">{t.admin[labelKey]}</span>
                    <span className="mt-0.5 block text-xs leading-relaxed text-ink-muted">{t.admin[helpKey]}</span>
                  </span>
                  <input
                    type="checkbox"
                    className="h-4 w-4 shrink-0 accent-teal"
                    checked={settings[flag] !== false}
                    disabled={busy}
                    onChange={(event) => void patchSetting(flag, event.target.checked, t.admin[labelKey])}
                  />
                </label>
              ))}
            </div>
            <form
              className="space-y-3 border-t border-line pt-5"
              onSubmit={(event) => {
                event.preventDefault();
                void (async () => {
                  setBusy(true);
                  setError(null);
                  setMessage(null);
                  try {
                    await apiFetch<TenantSettings>("tenant/settings", {
                      method: "PATCH",
                      idempotencyKey: newIdempotencyKey(),
                      body: {
                        receipt_iva_rate_percent: ivaRate,
                        receipt_retention_rate_percent: retentionRate,
                        receipt_other_deduction_rate_percent: otherDeductionRate,
                      },
                    });
                    await refreshSettings();
                    setMessage(t.admin.settingsSaved);
                  } catch (err) {
                    setError(formatApiError(err));
                  } finally {
                    setBusy(false);
                  }
                })();
              }}
            >
              <div>
                <p className="font-medium text-sm">{t.admin.receiptTaxRatesTitle}</p>
                <p className="text-ink-muted text-xs leading-relaxed mt-0.5">{t.admin.receiptTaxRatesHelp}</p>
              </div>
              <div className="grid gap-3 sm:grid-cols-3">
                {(
                  [
                    ["iva", t.admin.receiptIvaRate, ivaRate, setIvaRate],
                    ["retention", t.admin.receiptRetentionRate, retentionRate, setRetentionRate],
                    ["other", t.admin.receiptOtherDeductionRate, otherDeductionRate, setOtherDeductionRate],
                  ] as const
                ).map(([key, label, value, setValue]) => (
                  <label key={key} className="block space-y-1">
                    <span className="text-sm font-medium">{label}</span>
                    <span className="relative block">
                      <input
                        type="number"
                        min="0"
                        max="100"
                        step="0.01"
                        className="w-full border border-line py-2 pl-2.5 pr-7 tabular-nums"
                        value={value}
                        disabled={busy}
                        onChange={(event) => setValue(event.target.value)}
                      />
                      <span
                        aria-hidden
                        className="pointer-events-none absolute inset-y-0 right-2.5 flex items-center text-xs text-ink-muted"
                      >
                        %
                      </span>
                    </span>
                  </label>
                ))}
              </div>
              <button type="submit" disabled={busy} className="min-h-9 bg-teal px-4 text-sm text-surface-raised disabled:opacity-40">
                {t.admin.receiptTaxRatesSave}
              </button>
            </form>
          </div>
        ) : null}

        {activeModule?.kind === "balance" ? (
          <form onSubmit={saveTrackingWindow} className="space-y-4">
            <p className="text-sm text-ink-muted leading-relaxed">{t.admin.trackingHelp}</p>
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
          </form>
        ) : null}

        {activeModule?.kind === "counts" ? (
          <form onSubmit={saveCountPolicy} className="space-y-4">
            <p className="text-sm text-ink-muted leading-relaxed">{t.admin.countsPolicyHelp}</p>
            <div className="grid gap-4">
              <label className="block space-y-1">
                <span className="font-medium">{t.admin.countVarianceLabel}</span>
                <input
                  type="number"
                  min="0"
                  step="any"
                  className="w-full border border-line px-2.5 py-2"
                  value={countVariance}
                  disabled={busy}
                  onChange={(e) => setCountVariance(e.target.value)}
                />
                <span className="text-xs text-ink-muted">{t.admin.countVarianceHelp}</span>
              </label>
              <label className="block space-y-1">
                <span className="font-medium">{t.admin.countApproverThresholdLabel}</span>
                <input
                  type="number"
                  min="0"
                  step="any"
                  className="w-full border border-line px-2.5 py-2"
                  value={countApproverThreshold}
                  disabled={busy}
                  onChange={(e) => setCountApproverThreshold(e.target.value)}
                />
                <span className="text-xs text-ink-muted">{t.admin.countApproverThresholdHelp}</span>
              </label>
              <label className="block space-y-1">
                <span className="font-medium">{t.admin.countStaleDaysLabel}</span>
                <input
                  type="number"
                  min="1"
                  max="365"
                  step="1"
                  className="w-full border border-line px-2.5 py-2"
                  value={countStaleDays}
                  disabled={busy}
                  onChange={(e) => setCountStaleDays(e.target.value)}
                />
                <span className="text-xs text-ink-muted">{t.admin.countStaleDaysHelp}</span>
              </label>
            </div>
            <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
              <button
                type="submit"
                disabled={busy}
                className="bg-teal text-surface-raised disabled:opacity-40 px-4 py-2"
              >
                {t.admin.countsPolicySave}
              </button>
            </div>
          </form>
        ) : null}
      </DetailDialog>
    </div>
  );
}
