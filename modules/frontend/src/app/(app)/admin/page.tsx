"use client";


import { Select } from "@/components/Select";
import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState, type ReactNode } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { DetailDialog } from "@/components/DetailDialog";
import { ErrorPanel } from "@/components/ErrorPanel";
import {
  BrowserIcon,
  CodeIcon,
  ExternalLinkIcon,
  HeartPulseIcon,
  LayersIcon,
  ServerIcon,
} from "@/components/icons/NavIcons";
import { LOCALES, LOCALE_LABELS, type Locale } from "@/i18n/locales";
import { ModuleTitle } from "@/components/ModuleTitle";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { hasPermission, hasTenantAdmin } from "@/lib/acl";
import { DASHBOARD_TAB_FLAGS, type DashboardTabFlag } from "@/lib/dashboardTabs";
import {
  PROCUREMENT_STATUS_HIGHLIGHT_MODES,
  DEFAULT_PROCUREMENT_STATUS_HIGHLIGHT_MODE,
  type ProcurementStatusHighlightMode,
} from "@/lib/procurementStatusVisual";
import {
  CORRECTION_AUDIT_FIELDS,
  DEFAULT_CORRECTION_AUDIT_FIELD_TONES,
  mergeCorrectionAuditFieldTones,
  type CorrectionAuditFieldToneMap,
} from "@/lib/correctionAuditFieldTones";
import {
  DEFAULT_PO_STATUS_TONES,
  PO_HEADER_STATUSES,
  mergePoStatusTones,
  type PoStatusToneMap,
} from "@/lib/poStatusTones";
import {
  DEFAULT_RECEIPT_STATUS_ROW_TONES,
  RECEIPT_IMPORT_STATES,
  RECEIPT_STATUS_TONES,
  mergeReceiptStatusRowTones,
  type ReceiptImportState,
  type ReceiptStatusTone,
  type ReceiptStatusToneMap,
} from "@/lib/receiptStatusTones";
import type { TenantSettings } from "@/lib/types";

const RECEIPT_STATE_LABEL_KEY: Record<
  ReceiptImportState,
  | "receiptStateUploaded"
  | "receiptStateExtracting"
  | "receiptStateNeedsReview"
  | "receiptStatePendingApproval"
  | "receiptStateApprovedForApply"
  | "receiptStateFinalized"
  | "receiptStateFailed"
  | "receiptStateCancelled"
  | "receiptStateCancelledByApprover"
> = {
  uploaded: "receiptStateUploaded",
  extracting: "receiptStateExtracting",
  needs_review: "receiptStateNeedsReview",
  pending_approval: "receiptStatePendingApproval",
  approved_for_apply: "receiptStateApprovedForApply",
  finalized: "receiptStateFinalized",
  failed: "receiptStateFailed",
  cancelled: "receiptStateCancelled",
  cancelled_by_approver: "receiptStateCancelledByApprover",
};

const RECEIPT_TONE_LABEL_KEY: Record<
  ReceiptStatusTone,
  | "receiptToneNeutral"
  | "receiptToneInfo"
  | "receiptToneWarn"
  | "receiptToneOk"
  | "receiptToneDanger"
  | "receiptToneTeal"
> = {
  neutral: "receiptToneNeutral",
  info: "receiptToneInfo",
  warn: "receiptToneWarn",
  ok: "receiptToneOk",
  danger: "receiptToneDanger",
  teal: "receiptToneTeal",
};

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
      manageHref?: "/admin/access-requests" | "/admin/insights#expiry";
      manageLabelKey?: "expiryExposureOpen";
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
    }
  | {
      id: "dashboard_tabs";
      kind: "dashboard";
      labelKey: "dashboardTabsToggle";
      helpKey: "dashboardTabsToggleHelp";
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
    manageHref: "/admin/insights#expiry",
    manageLabelKey: "expiryExposureOpen",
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
  {
    id: "dashboard_tabs",
    kind: "dashboard",
    labelKey: "dashboardTabsToggle",
    helpKey: "dashboardTabsToggleHelp",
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

function resolveHealthDisplay(
  healthStatus: string,
  readiness: string,
  labels: { healthHealthy: string; healthDegraded: string; healthUnknown: string },
): { dotClass: string; pillClass: string; iconClass: string; label: string } {
  if (healthStatus === "ok" && readiness !== "not_ready") {
    return {
      dotClass: "bg-ok",
      pillClass: "border-ok/30 bg-ok-soft text-ok",
      iconClass: "bg-ok-soft text-ok border-ok/25",
      label: labels.healthHealthy,
    };
  }
  if (readiness === "not_ready" || (healthStatus !== "" && healthStatus !== "ok")) {
    return {
      dotClass: "bg-block",
      pillClass: "border-block/30 bg-block-soft text-block",
      iconClass: "bg-block-soft text-block border-block/25",
      label: labels.healthDegraded,
    };
  }
  return {
    dotClass: "bg-ink-placeholder",
    pillClass: "border-line bg-surface-sunken text-ink-muted",
    iconClass: "bg-surface-sunken text-ink-muted border-line/80",
    label: labels.healthUnknown,
  };
}

function formatApiVersion(raw: string): string {
  const value = raw.trim();
  if (!value) return "";
  return /^v\d/i.test(value) ? value : `v${value}`;
}

export default function AdminConsolePage() {
  const { auth, settings, refreshSettings } = useSelectedBin();
  const t = useMessages();
  const { locale } = useLocale();
  const moduleTiles = useMemo(
    () =>
      [...MODULE_ENTRIES].sort((left, right) =>
        t.admin[left.labelKey].localeCompare(t.admin[right.labelKey], locale.replaceAll("_", "-"), {
          sensitivity: "base",
        }),
      ),
    [locale, t.admin],
  );
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [pendingAccessRequests, setPendingAccessRequests] = useState(0);
  const [configModuleId, setConfigModuleId] = useState<ModuleEntry["id"] | null>(null);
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
  const [statusTones, setStatusTones] = useState<ReceiptStatusToneMap>(() =>
    mergeReceiptStatusRowTones(settings.receipt_status_row_tones),
  );
  const [poStatusTones, setPoStatusTones] = useState<PoStatusToneMap>(() =>
    mergePoStatusTones(settings.po_status_tones),
  );
  const [auditFieldTones, setAuditFieldTones] = useState<CorrectionAuditFieldToneMap>(() =>
    mergeCorrectionAuditFieldTones(settings.correction_audit_field_tones),
  );
  const [statusHighlightMode, setStatusHighlightMode] = useState<ProcurementStatusHighlightMode>(
    settings.procurement_status_highlight_mode ?? DEFAULT_PROCUREMENT_STATUS_HIGHLIGHT_MODE,
  );
  const [platform, setPlatform] = useState<{
    api: string;
    frontend: string;
    backend: string;
    orchestrator: string;
    healthStatus: string;
    readiness: string;
  } | "unavailable" | null>(null);
  const [versionsOpen, setVersionsOpen] = useState(false);
  const [massUnits, setMassUnits] = useState<{ code: string; name: string }[]>([
    { code: "kg", name: "Kilogram" },
    { code: "g", name: "Gram" },
    { code: "lb", name: "Pound" },
    { code: "ton", name: "Metric ton" },
  ]);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const res = await apiFetch<{ items: { code: string; name: string; type_code: string }[] }>(
          "uom/units",
        );
        const filtered = (res.items ?? [])
          .filter((u) => u.type_code === "mass")
          .map((u) => ({ code: u.code, name: u.name }));
        if (!cancelled && filtered.length > 0) setMassUnits(filtered);
      } catch {
        // Keep fallback mass options when offline or restricted.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setCountVariance(settings.count_variance_tolerance);
    setCountApproverThreshold(settings.count_approver_threshold ?? "");
    setCountStaleDays(String(settings.count_stale_days));
    setSessionIdleDraft(String(settings.session_idle_timeout_minutes ?? 15));
    setIvaRate(settings.receipt_iva_rate_percent ?? "19");
    setRetentionRate(settings.receipt_retention_rate_percent ?? "0");
    setOtherDeductionRate(settings.receipt_other_deduction_rate_percent ?? "0");
    setStatusTones(mergeReceiptStatusRowTones(settings.receipt_status_row_tones));
    setPoStatusTones(mergePoStatusTones(settings.po_status_tones));
    setAuditFieldTones(mergeCorrectionAuditFieldTones(settings.correction_audit_field_tones));
    setStatusHighlightMode(
      settings.procurement_status_highlight_mode ?? DEFAULT_PROCUREMENT_STATUS_HIGHLIGHT_MODE,
    );
  }, [
    settings.count_variance_tolerance,
    settings.count_approver_threshold,
    settings.count_stale_days,
    settings.session_idle_timeout_minutes,
    settings.receipt_iva_rate_percent,
    settings.receipt_retention_rate_percent,
    settings.receipt_other_deduction_rate_percent,
    settings.receipt_status_row_tones,
    settings.correction_audit_field_tones,
    settings.po_status_tones,
    settings.procurement_status_highlight_mode,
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

  useEffect(() => {
    if (!hasTenantAdmin(auth)) {
      setPlatform(null);
      return;
    }
    if (!versionsOpen) return;
    let cancelled = false;
    void (async () => {
      try {
        const response = await fetch("/api/platform", { credentials: "same-origin" });
        if (!response.ok) throw new Error("platform");
        const body = (await response.json()) as {
          api_version?: string;
          release?: string;
          backend_version?: string;
          frontend_version?: string;
          orchestrator_version?: string;
          health_status?: string;
          readiness?: string;
        };
        if (!cancelled) {
          setPlatform({
            api: body.api_version ?? "",
            frontend: body.frontend_version ?? "",
            backend: body.backend_version ?? body.release ?? "",
            orchestrator: body.orchestrator_version ?? "",
            healthStatus: body.health_status ?? "",
            readiness: body.readiness ?? "unknown",
          });
        }
      } catch {
        if (!cancelled) setPlatform("unavailable");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [auth, versionsOpen]);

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

  async function patchSetting(flag: ModuleFlag | DashboardTabFlag, enabled: boolean, label: string) {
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

  async function patchFeedWeightUom(uomCode: string) {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await apiFetch<TenantSettings>("tenant/settings", {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: { feed_weight_uom: uomCode },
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

  const activeModule = MODULE_ENTRIES.find((entry) => entry.id === configModuleId) ?? null;

  const canInsightsAdmin =
    hasPermission(auth, "insights.configure") || hasPermission(auth, "insights.scope.assign");

  const manageLinks = [
    {
      href: "/admin/user-management",
      label: t.admin.openUserManagement,
      help: t.admin.openUserManagementHelp,
      primary: true,
      badge: "access-requests" as const,
    },
    ...(canInsightsAdmin
      ? [
          {
            href: "/admin/insights",
            label: t.admin.openInsightsAdmin,
            help: t.admin.openInsightsAdminHelp,
            primary: true,
            badge: null,
          },
        ]
      : []),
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
      badge: null as null,
    },
  ];

  return (
    <div className="space-y-8 w-full min-w-0">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 max-w-2xl">
          <ModuleTitle title={t.admin.consoleTitle} helpSlug="admin" helpAnchor="console" />
          <p className="text-ink-muted mt-1.5 leading-relaxed">
            {t.admin.consoleSubtitle}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setVersionsOpen(true)}
          aria-label={t.admin.platformVersionsButton}
          title={t.admin.platformVersionsButton}
          className="inline-flex h-10 w-10 shrink-0 items-center justify-center self-start rounded-md border border-line bg-surface text-ink-muted shadow-[var(--shadow-soft)] transition-colors hover:border-teal/50 hover:bg-teal-soft/40 hover:text-teal-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
        >
          <LayersIcon className="h-5 w-5" />
        </button>
      </header>

      <DetailDialog
        open={versionsOpen}
        title={t.admin.platformVersionsTitle}
        onClose={() => setVersionsOpen(false)}
        closeLabel={t.common.close}
      >
        {platform === "unavailable" ? (
          <p className="text-sm text-ink-muted" role="note">
            {t.admin.versionUnavailable}
          </p>
        ) : platform === null ? (
          <p className="text-sm text-ink-muted">{t.common.loading}</p>
        ) : (
          <div className="space-y-3">
            {(() => {
              const health = resolveHealthDisplay(
                platform.healthStatus,
                platform.readiness,
                t.admin,
              );
              return (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-line/80 bg-surface px-3.5 py-2.5">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <span
                      className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md border ${health.iconClass}`}
                      aria-hidden="true"
                    >
                      <HeartPulseIcon className="h-4 w-4" />
                    </span>
                    <span className="text-xs font-bold uppercase tracking-[0.04em] text-ink-muted">
                      {t.admin.healthLabel}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex min-h-[30px] items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${health.pillClass}`}
                    >
                      <span className={`h-2 w-2 rounded-full ${health.dotClass}`} aria-hidden="true" />
                      <span>{health.label}</span>
                    </span>
                    <a
                      href="/api/platform"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="code inline-flex min-h-[30px] items-center gap-1.5 rounded-sm border border-line-strong/60 bg-surface-raised px-2.5 py-0.5 text-xs font-medium text-ink transition-colors hover:border-teal hover:bg-teal-soft/50 hover:text-teal-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
                      aria-label={t.admin.healthDetailsTitle}
                      title={t.admin.healthDetailsTitle}
                    >
                      <span>{t.admin.healthDetailsLink}</span>
                      <ExternalLinkIcon className="h-3.5 w-3.5" />
                    </a>
                  </div>
                </div>
              );
            })()}

            <dl className="divide-y divide-line/70 rounded-md border border-line/80 bg-surface">
              {[
                {
                  label: t.admin.frontendVersionLabel,
                  value: platform.frontend,
                  Icon: BrowserIcon,
                  iconClass: "border-teal/25 bg-teal-soft/45 text-teal-deep",
                },
                {
                  label: t.admin.backendVersionLabel,
                  value: platform.backend,
                  Icon: ServerIcon,
                  iconClass: "border-line/80 bg-surface-sunken text-ink-muted",
                },
                {
                  label: t.admin.orchestratorVersionLabel,
                  value: platform.orchestrator,
                  Icon: LayersIcon,
                  iconClass: "border-line/80 bg-surface-sunken text-ink-muted",
                },
              ].map(({ label, value, Icon, iconClass }) => (
                <div
                  key={label}
                  className="flex items-center justify-between gap-4 px-3.5 py-2.5"
                >
                  <dt className="flex min-w-0 items-center gap-2.5">
                    <span
                      className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md border ${iconClass}`}
                      aria-hidden="true"
                    >
                      <Icon className="h-3.5 w-3.5" />
                    </span>
                    <span className="text-xs font-semibold uppercase tracking-[0.04em] text-ink-muted">
                      {label}
                    </span>
                  </dt>
                  <dd className="shrink-0">
                    {value ? (
                      <span className="code inline-block rounded-sm border border-line/80 bg-surface-raised px-2 py-0.5 text-xs font-medium text-ink">
                        {value}
                      </span>
                    ) : (
                      <span className="text-xs text-ink-muted">{t.admin.releaseUnknown}</span>
                    )}
                  </dd>
                </div>
              ))}

              <div className="flex flex-wrap items-center justify-between gap-3 px-3.5 py-2.5">
                <dt className="flex min-w-0 items-center gap-2.5">
                  <span
                    className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-teal/30 bg-teal-soft/60 text-teal-deep"
                    aria-hidden="true"
                  >
                    <CodeIcon className="h-3.5 w-3.5" />
                  </span>
                  <span className="text-xs font-semibold uppercase tracking-[0.04em] text-ink-muted">
                    {t.admin.apiVersionLabel}
                  </span>
                </dt>
                <dd className="flex shrink-0 items-center gap-2">
                  {platform.api ? (
                    <>
                      <span className="code inline-block rounded-sm border border-line/80 bg-surface-raised px-2 py-0.5 text-xs font-medium text-ink">
                        {formatApiVersion(platform.api)}
                      </span>
                      <a
                        href="/docs"
                        target="_blank"
                        rel="noopener noreferrer"
                        className="code inline-flex min-h-[30px] items-center gap-1.5 rounded-sm border border-teal bg-teal px-2.5 py-0.5 text-xs font-medium text-surface-raised transition-colors hover:border-teal-deep hover:bg-teal-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
                        aria-label={t.admin.openApiDocs}
                        title={t.admin.openApiDocs}
                      >
                        <span>{t.admin.swaggerLinkLabel}</span>
                        <ExternalLinkIcon className="h-3.5 w-3.5" />
                      </a>
                    </>
                  ) : (
                    <span className="text-xs text-ink-muted">{t.admin.releaseUnknown}</span>
                  )}
                </dd>
              </div>
            </dl>
          </div>
        )}
      </DetailDialog>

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
                      className="shrink-0 inline-flex min-w-[1.35rem] items-center justify-center rounded-sm bg-teal text-surface-raised px-1.5 py-0.5 text-xs font-semibold"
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
            <Select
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
            </Select>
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
          <label className="vp-tile text-sm h-full block">
            <span className="font-medium">{t.admin.feedWeightUomLabel}</span>
            <Select
              className="mt-2 w-full border border-line px-2.5 py-2"
              value={settings.feed_weight_uom ?? "kg"}
              disabled={busy}
              onChange={(event) => void patchFeedWeightUom(event.target.value)}
            >
              {massUnits.map((u) => (
                <option key={u.code} value={u.code}>
                  {u.code} — {u.name}
                </option>
              ))}
            </Select>
            <span className="text-ink-muted mt-1 block">{t.admin.feedWeightUomHelp}</span>
          </label>
        </div>
      </TileSection>

      <TileSection title={t.admin.modulesTitle} help={t.admin.modulesHelp}>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {moduleTiles.map((item) => {
            const procurementOn = [
              settings.procurement_requests_enabled !== false,
              settings.procurement_orders_enabled !== false,
              settings.procurement_receive_enabled !== false,
            ].filter(Boolean).length;
            const dashboardOn = DASHBOARD_TAB_FLAGS.filter((tab) => settings[tab.flag] !== false).length;
            const status =
              item.kind === "procurement"
                ? procurementOn === 3
                  ? t.admin.moduleOn
                  : procurementOn === 0
                    ? t.admin.moduleOff
                    : t.admin.moduleConfigured
                : item.kind === "dashboard"
                  ? dashboardOn === DASHBOARD_TAB_FLAGS.length
                    ? t.admin.moduleOn
                    : dashboardOn === 0
                      ? t.admin.moduleOff
                      : t.admin.moduleConfigured
                  : item.kind === "toggle"
                    ? isToggleEnabled(item.flag)
                      ? t.admin.moduleOn
                      : t.admin.moduleOff
                    : t.admin.moduleConfigured;
            const statusOn =
              item.kind === "procurement"
                ? procurementOn > 0
                : item.kind === "dashboard"
                  ? dashboardOn > 0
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
            {activeModule.manageHref &&
            (activeModule.flag !== "compliance_module_enabled" || settings.compliance_module_enabled) ? (
              <Link
                href={activeModule.manageHref}
                className="inline-block text-sm text-teal underline underline-offset-2 hover:text-teal-deep"
                onClick={() => setConfigModuleId(null)}
              >
                {activeModule.manageLabelKey ? t.admin[activeModule.manageLabelKey] : t.admin.moduleOpenManage}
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
              <button type="submit" disabled={busy} className="min-h-9 vp-btn-primary px-4 text-sm disabled:opacity-40">
                {t.admin.receiptTaxRatesSave}
              </button>
            </form>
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
                        receipt_status_row_tones: statusTones,
                        po_status_tones: poStatusTones,
                        correction_audit_field_tones: auditFieldTones,
                        procurement_status_highlight_mode: statusHighlightMode,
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
                <p className="font-medium text-sm">{t.admin.procurementStatusVisualTitle}</p>
                <p className="text-ink-muted text-xs leading-relaxed mt-0.5">
                  {t.admin.procurementStatusVisualHelp}
                </p>
              </div>
              <label className="flex flex-col gap-1 text-sm sm:flex-row sm:items-center sm:justify-between">
                <span className="font-medium">{t.admin.procurementStatusHighlightMode}</span>
                <Select
                  className="vp-input min-h-9 min-w-[14rem] px-2 text-sm"
                  value={statusHighlightMode}
                  disabled={busy}
                  onChange={(event) =>
                    setStatusHighlightMode(event.target.value as ProcurementStatusHighlightMode)
                  }
                >
                  {PROCUREMENT_STATUS_HIGHLIGHT_MODES.map((mode) => (
                    <option key={mode} value={mode}>
                      {t.admin.procurementStatusHighlightOption[mode]}
                    </option>
                  ))}
                </Select>
              </label>
              <div>
                <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">
                  {t.admin.poStatusTonesHeading}
                </p>
              </div>
              <ul className="divide-y divide-line/70 border border-line/80">
                {PO_HEADER_STATUSES.map((status) => (
                  <li
                    key={status}
                    className="flex flex-wrap items-center justify-between gap-3 px-3 py-2.5"
                  >
                    <span className="min-w-0 flex items-center gap-2">
                      <span
                        className="vp-tone-swatch"
                        data-tone={poStatusTones[status]}
                        aria-hidden
                      />
                      <span className="text-sm font-medium">{t.procurement.poStatus[status]}</span>
                    </span>
                    <Select
                      className="vp-input min-h-9 min-w-[11rem] px-2 text-sm"
                      value={poStatusTones[status]}
                      disabled={busy}
                      onChange={(event) => {
                        const tone = event.target.value as ReceiptStatusTone;
                        setPoStatusTones((prev) => ({ ...prev, [status]: tone }));
                      }}
                    >
                      {RECEIPT_STATUS_TONES.map((tone) => (
                        <option key={tone} value={tone}>
                          {t.admin[RECEIPT_TONE_LABEL_KEY[tone]]}
                        </option>
                      ))}
                    </Select>
                  </li>
                ))}
              </ul>
              <div>
                <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">
                  {t.admin.correctionAuditFieldTonesHeading}
                </p>
                <p className="text-ink-muted text-xs leading-relaxed mt-0.5">
                  {t.admin.correctionAuditFieldTonesHelp}
                </p>
              </div>
              <ul className="divide-y divide-line/70 border border-line/80">
                {CORRECTION_AUDIT_FIELDS.map((field) => (
                  <li
                    key={field}
                    className="flex flex-wrap items-center justify-between gap-3 px-3 py-2.5"
                  >
                    <span className="min-w-0 flex items-center gap-2">
                      <span
                        className="vp-tone-swatch"
                        data-tone={auditFieldTones[field]}
                        aria-hidden
                      />
                      <span className="text-sm font-medium">
                        {t.ledger.auditFields[field] ?? field}
                      </span>
                    </span>
                    <Select
                      className="vp-input min-h-9 min-w-[11rem] px-2 text-sm"
                      value={auditFieldTones[field]}
                      disabled={busy}
                      onChange={(event) => {
                        const tone = event.target.value as ReceiptStatusTone;
                        setAuditFieldTones((prev) => ({ ...prev, [field]: tone }));
                      }}
                    >
                      {RECEIPT_STATUS_TONES.map((tone) => (
                        <option key={tone} value={tone}>
                          {t.admin[RECEIPT_TONE_LABEL_KEY[tone]]}
                        </option>
                      ))}
                    </Select>
                  </li>
                ))}
              </ul>
              <div>
                <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">
                  {t.admin.receiptStatusTonesHeading}
                </p>
              </div>
              <ul className="divide-y divide-line/70 border border-line/80">
                {RECEIPT_IMPORT_STATES.map((state) => (
                  <li
                    key={state}
                    className="flex flex-wrap items-center justify-between gap-3 px-3 py-2.5"
                  >
                    <span className="min-w-0 flex items-center gap-2">
                      <span
                        className="vp-tone-swatch"
                        data-tone={statusTones[state]}
                        aria-hidden
                      />
                      <span className="text-sm font-medium">
                        {t.procurement[RECEIPT_STATE_LABEL_KEY[state]]}
                      </span>
                    </span>
                    <label className="flex items-center gap-2 text-sm">
                      <span className="sr-only">
                        {t.procurement[RECEIPT_STATE_LABEL_KEY[state]]}
                      </span>
                      <Select
                        className="vp-input min-h-9 min-w-[11rem] px-2 text-sm"
                        value={statusTones[state]}
                        disabled={busy}
                        onChange={(event) => {
                          const tone = event.target.value as ReceiptStatusTone;
                          setStatusTones((prev) => ({ ...prev, [state]: tone }));
                        }}
                      >
                        {RECEIPT_STATUS_TONES.map((tone) => (
                          <option key={tone} value={tone}>
                            {t.admin[RECEIPT_TONE_LABEL_KEY[tone]]}
                          </option>
                        ))}
                      </Select>
                    </label>
                  </li>
                ))}
              </ul>
              <div className="flex flex-wrap gap-2">
                <button
                  type="submit"
                  disabled={busy}
                  className="min-h-9 vp-btn-primary px-4 text-sm disabled:opacity-40"
                >
                  {t.admin.receiptStatusTonesSave}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  className="min-h-9 border border-line bg-surface-raised px-4 text-sm text-ink disabled:opacity-40"
                  onClick={() => {
                    setStatusTones({ ...DEFAULT_RECEIPT_STATUS_ROW_TONES });
                    setPoStatusTones({ ...DEFAULT_PO_STATUS_TONES });
                    setAuditFieldTones({ ...DEFAULT_CORRECTION_AUDIT_FIELD_TONES });
                    setStatusHighlightMode(DEFAULT_PROCUREMENT_STATUS_HIGHLIGHT_MODE);
                  }}
                >
                  {t.admin.receiptStatusTonesReset}
                </button>
              </div>
            </form>
          </div>
        ) : null}

        {activeModule?.kind === "dashboard" ? (
          <div className="space-y-4">
            <p className="text-sm text-ink-muted leading-relaxed">{t.admin.dashboardTabsToggleHelp}</p>
            <div className="divide-y divide-line/70 border border-line/80">
              <div className="flex items-center justify-between gap-4 px-3 py-3">
                <span className="min-w-0">
                  <span className="block text-sm font-medium">{t.insights.overview}</span>
                  <span className="mt-0.5 block text-xs leading-relaxed text-ink-muted">
                    {t.admin.dashboardSummaryFixed}
                  </span>
                </span>
                <input type="checkbox" className="h-4 w-4 shrink-0 accent-teal" checked disabled />
              </div>
              {DASHBOARD_TAB_FLAGS.map((tab) => {
                const labels: Record<DashboardTabFlag, string> = {
                  dashboard_purchasing_enabled: t.insights.purchasing,
                  dashboard_monthly_enabled: t.insights.monthly,
                  dashboard_stock_enabled: t.insights.stock,
                  dashboard_waste_enabled: t.insights.waste,
                  dashboard_balance_enabled: t.insights.balance,
                  dashboard_deep_analysis_enabled: t.insights.deepAnalysis,
                };
                const label = labels[tab.flag];
                return (
                  <label
                    key={tab.flag}
                    className="flex cursor-pointer items-center justify-between gap-4 px-3 py-3 transition-colors hover:bg-teal-soft/40"
                  >
                    <span className="text-sm font-medium">{label}</span>
                    <input
                      type="checkbox"
                      className="h-4 w-4 shrink-0 accent-teal"
                      checked={settings[tab.flag] !== false}
                      disabled={busy}
                      onChange={(event) => void patchSetting(tab.flag, event.target.checked, label)}
                    />
                  </label>
                );
              })}
            </div>
          </div>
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
                className="vp-btn-primary disabled:opacity-40 px-4 py-2"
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
