"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleTitle } from "@/components/ModuleTitle";
import { InsightsPhase7Panel } from "./InsightsPhase7Panel";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { hasPermission, hasTenantAdmin } from "@/lib/acl";
import { apiFetch, formatApiError, newIdempotencyKey } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { formatDateTime } from "@/lib/formatDate";
import {
  formatSettingValue,
  getInsightsScope,
  listInsightsAudit,
  listInsightsSettings,
  overrideProvenanceLabel,
  parseDraftValue,
  replaceInsightsScope,
  revokeInsightsOverride,
  saveInsightsOverride,
  SCOPE_DIMENSIONS,
  SCOPE_MODES,
  tenantEffectiveValue,
  type AuditEvent,
  type ScopeMode,
  type ScopeRow,
  type SettingRow,
} from "@/lib/insightsAdmin";
import type { TenantSettings } from "@/lib/types";

type DirectoryUser = { id: string; email: string; display_name: string | null; is_active: boolean };

const MODULE_KEYS = ["insights_module_enabled", "insights_cost_enabled"] as const;
const RANGE_KEYS = [
  "insights_default_range_days",
  "insights_default_bucket",
  "insights_max_range_days",
  "waste_rate_min_cost",
] as const;
const BALANCE_KEYS = [
  "tracking_lookback_periods",
  "tracking_tolerance_mode",
  "tracking_tolerance_value",
  "tracking_metrics_alerting",
] as const;
const THRESHOLD_KEYS = [
  "cover_demand_basis",
  "cover_trailing_days",
  "cover_min_days",
  "cover_use_policy_lead_time",
  "cover_max_days",
  "waste_rate_target_pct",
  "ppv_tolerance_pct",
  "lead_time_tolerance_pct",
  "fill_rate_grace_days",
] as const;
const EXPIRY_KEYS = ["expiry_buckets_days", "expiry_scan_within_days", "expiry_include_feed"] as const;
const KPI_KEYS = ["insights_kpi_cards", "panel_kpi_cards"] as const;
const LANDING_KEYS = ["landing_route_by_role"] as const;

const fieldClass = "mt-1 w-full border border-line px-2.5 py-2 text-sm";

export default function AdminInsightsPage() {
  const { auth, settings, refreshSettings } = useSelectedBin();
  const t = useMessages();
  const { locale } = useLocale();
  const a = t.admin;
  const canConfigure = hasPermission(auth, "insights.configure") || hasTenantAdmin(auth);
  const canScope = hasPermission(auth, "insights.scope.assign") || hasTenantAdmin(auth);

  const [settingsRows, setSettingsRows] = useState<SettingRow[]>([]);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [previewKey, setPreviewKey] = useState<string | null>(null);

  const [overrideKey, setOverrideKey] = useState("cover_min_days");
  const [overrideLevel, setOverrideLevel] = useState("site");
  const [overrideSubject, setOverrideSubject] = useState("");
  const [overrideValue, setOverrideValue] = useState("");

  const [granularity, setGranularity] = useState(settings.tracking_granularity);
  const [lookback, setLookback] = useState(String(settings.tracking_lookback_periods));
  const [tolMode, setTolMode] = useState(settings.tracking_tolerance_mode);
  const [tolValue, setTolValue] = useState(settings.tracking_tolerance_value);

  const [users, setUsers] = useState<DirectoryUser[]>([]);
  const [scopeUserId, setScopeUserId] = useState("");
  const [scope, setScope] = useState<ScopeRow | null>(null);
  const [scopeMode, setScopeMode] = useState<ScopeMode>("inherit_grants");
  const [ruleDimension, setRuleDimension] = useState<string>("site");
  const [ruleValue, setRuleValue] = useState("");
  const [draftRules, setDraftRules] = useState<{ dimension: string; value: string }[]>([]);
  const [audit, setAudit] = useState<AuditEvent[]>([]);

  const byKey = useMemo(() => {
    const map = new Map<string, SettingRow>();
    for (const row of settingsRows) map.set(row.key, row);
    return map;
  }, [settingsRows]);

  const reload = useCallback(async () => {
    if (!canConfigure && !canScope) return;
    setError(null);
    setStale(false);
    if (canConfigure) {
      const rows = await listInsightsSettings();
      setSettingsRows(rows);
      const next: Record<string, string> = {};
      for (const row of rows) {
        if (!row.tenant_managed) next[row.key] = formatSettingValue(tenantEffectiveValue(row));
      }
      setDrafts(next);
    }
    if (canConfigure || canScope) {
      try {
        setAudit(await listInsightsAudit(40));
      } catch {
        setAudit([]);
      }
    }
  }, [canConfigure, canScope]);

  useEffect(() => {
    if (!settings.compliance_module_enabled || window.location.hash !== "#expiry") return;
    document.getElementById("expiry")?.scrollIntoView();
  }, [settings.compliance_module_enabled, settingsRows]);

  useEffect(() => {
    setGranularity(settings.tracking_granularity);
    setLookback(String(settings.tracking_lookback_periods));
    setTolMode(settings.tracking_tolerance_mode);
    setTolValue(settings.tracking_tolerance_value);
  }, [settings]);

  useEffect(() => {
    let live = true;
    reload().catch((err: unknown) => {
      if (!live) return;
      setError(formatApiError(err));
    });
    return () => {
      live = false;
    };
  }, [reload]);

  useEffect(() => {
    if (!canScope) return;
    let live = true;
    apiFetch<{ items: DirectoryUser[] }>("admin/users")
      .then((body) => {
        if (!live) return;
        setUsers((body.items ?? []).filter((user) => user.is_active));
      })
      .catch(() => {
        /* directory may be tenant_admin-only; scope still works with a pasted UUID */
      });
    return () => {
      live = false;
    };
  }, [canScope]);

  async function loadScope(userId: string) {
    setScopeUserId(userId);
    setScope(null);
    setDraftRules([]);
    if (!userId) return;
    setBusy(true);
    setError(null);
    try {
      const found = await getInsightsScope(userId);
      setScope(found);
      setScopeMode(found.mode as ScopeMode);
      setDraftRules(found.rules.map((rule) => ({ dimension: rule.dimension, value: rule.value })));
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  function catchStale(err: unknown): boolean {
    if (err instanceof ApiClientError && err.errorCode === "STALE_VERSION") {
      setStale(true);
      setError({ title: "STALE_VERSION", guidance: a.insightsStaleGuidance });
      return true;
    }
    return false;
  }

  async function saveTenantSetting(key: string) {
    const row = byKey.get(key);
    if (!row || row.tenant_managed) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    setPreviewKey(null);
    try {
      let value: unknown;
      try {
        value = parseDraftValue(row, drafts[key] ?? "");
      } catch {
        setError({ title: a.insightsInvalidDraftTitle, guidance: a.insightsInvalidDraftGuidance });
        return;
      }
      await saveInsightsOverride({
        key,
        level: "tenant",
        value,
        expected_version: row.tenant?.version ?? null,
      });
      await reload();
      setMessage(a.settingsSaved);
    } catch (err) {
      if (!catchStale(err)) setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function saveBalanceDefaults(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await apiFetch<TenantSettings>("tenant/settings", {
        method: "PATCH",
        idempotencyKey: newIdempotencyKey(),
        body: {
          tracking_granularity: granularity,
          tracking_lookback_periods: Math.min(24, Math.max(1, Math.trunc(Number(lookback) || 3))),
          tracking_tolerance_mode: tolMode,
          tracking_tolerance_value: tolValue.trim() || "25",
        },
      });
      await refreshSettings();
      setMessage(a.settingsSaved);
    } catch (err) {
      setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function addOverride(event: FormEvent) {
    event.preventDefault();
    const row = byKey.get(overrideKey);
    if (!row) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const value = parseDraftValue(row, overrideValue);
      await saveInsightsOverride({
        key: overrideKey,
        level: overrideLevel,
        subject: overrideSubject,
        value,
      });
      setOverrideSubject("");
      setOverrideValue("");
      await reload();
      setMessage(a.insightsOverrideSaved);
    } catch (err) {
      if (!catchStale(err)) setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function revoke(id: string, version: number) {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await revokeInsightsOverride(id, version);
      await reload();
      setMessage(a.insightsOverrideRevoked);
    } catch (err) {
      if (!catchStale(err)) setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function saveScope(event: FormEvent) {
    event.preventDefault();
    if (!scopeUserId) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const saved = await replaceInsightsScope(scopeUserId, {
        mode: scopeMode,
        rules: scopeMode === "restricted" ? draftRules : [],
        expected_version: scope?.version ?? 0,
      });
      setScope(saved);
      setScopeMode(saved.mode as ScopeMode);
      setDraftRules(saved.rules.map((rule) => ({ dimension: rule.dimension, value: rule.value })));
      setMessage(a.insightsScopeSaved);
    } catch (err) {
      if (!catchStale(err)) setError(formatApiError(err));
    } finally {
      setBusy(false);
    }
  }

  if (!canConfigure && !canScope) {
    return (
      <div className="space-y-4 w-full min-w-0">
        <ModuleTitle title={a.insightsAdminTitle} helpSlug="admin" helpAnchor="insights" />
        <ErrorPanel title={a.insightsAdminDeniedTitle} guidance={a.insightsAdminDeniedGuidance} />
      </div>
    );
  }

  const provenanceCopy = {
    setForSite: a.insightsSetForSite,
    setForClass: a.insightsSetForClass,
    setForItem: a.insightsSetForItem,
    setForTenant: a.insightsSetForTenant,
  };

  function renderSettingEditor(keys: readonly string[]) {
    return (
      <div className="space-y-4">
        {keys.map((key) => {
          const row = byKey.get(key);
          if (!row || row.tenant_managed) return null;
          const draft = drafts[key] ?? "";
          const before = formatSettingValue(tenantEffectiveValue(row));
          const showPreview = previewKey === key && draft !== before;
          return (
            <div key={key} className="vp-tile space-y-2" id={`setting-${key}`}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="font-medium text-sm">{key}</span>
                <span className="text-xs text-ink-muted">{row.group}</span>
              </div>
              <p className="text-xs text-ink-muted text-pretty">{row.description}</p>
              {row.kind === "bool" || row.kind === "choice" ? (
                <select
                  className={fieldClass}
                  value={draft}
                  disabled={busy}
                  aria-label={key}
                  onChange={(event) => {
                    setDrafts((prev) => ({ ...prev, [key]: event.target.value }));
                    setPreviewKey(key);
                  }}
                >
                  {row.kind === "bool" ? (
                    <>
                      <option value="true">true</option>
                      <option value="false">false</option>
                    </>
                  ) : (
                    (row.choices ?? []).map((choice) => (
                      <option key={choice} value={choice}>
                        {choice}
                      </option>
                    ))
                  )}
                </select>
              ) : row.kind === "choice_set" ? (
                <fieldset className="space-y-1" disabled={busy}>
                  <legend className="sr-only">{key}</legend>
                  {(row.choices ?? []).map((choice) => {
                    const selected = new Set(
                      draft
                        .split(/[\s,]+/)
                        .map((part) => part.trim())
                        .filter(Boolean),
                    );
                    return (
                      <label key={choice} className="flex items-center gap-2 text-sm">
                        <input
                          type="checkbox"
                          checked={selected.has(choice)}
                          onChange={(event) => {
                            const next = new Set(selected);
                            if (event.target.checked) next.add(choice);
                            else next.delete(choice);
                            const ordered = (row.choices ?? []).filter((item) => next.has(item));
                            setDrafts((prev) => ({ ...prev, [key]: ordered.join(", ") }));
                            setPreviewKey(key);
                          }}
                        />
                        <span>{choice}</span>
                      </label>
                    );
                  })}
                </fieldset>
              ) : row.kind === "string_map" || row.kind === "ordered_choice_list" ? (
                <textarea
                  className={`${fieldClass} min-h-20 font-mono text-xs`}
                  value={draft}
                  disabled={busy}
                  aria-label={key}
                  spellCheck={false}
                  onChange={(event) => {
                    setDrafts((prev) => ({ ...prev, [key]: event.target.value }));
                    setPreviewKey(key);
                  }}
                />
              ) : (
                <input
                  className={fieldClass}
                  value={draft}
                  disabled={busy}
                  aria-label={key}
                  onChange={(event) => {
                    setDrafts((prev) => ({ ...prev, [key]: event.target.value }));
                    setPreviewKey(key);
                  }}
                />
              )}
              {showPreview ? (
                <p className="text-sm text-ink" data-testid={`preview-${key}`}>
                  {a.insightsWhatChanges
                    .replace("{before}", before || a.insightsEmptyValue)
                    .replace("{after}", draft || a.insightsEmptyValue)}
                </p>
              ) : null}
              <button
                type="button"
                className="min-h-9 bg-teal px-3 text-sm text-surface-raised disabled:opacity-60"
                disabled={busy || draft === before}
                onClick={() => void saveTenantSetting(key)}
              >
                {a.insightsSaveSetting}
              </button>
              {row.overrides.length > 0 ? (
                <ul className="space-y-2 border-t border-line pt-2 mt-2">
                  {row.overrides.map((over) => (
                    <li
                      key={over.id}
                      className="flex flex-wrap items-center justify-between gap-2 text-sm"
                      data-testid={`override-${over.key}-${over.level}`}
                    >
                      <span>
                        <span className="font-medium">{formatSettingValue(over.value)}</span>
                        {" · "}
                        <span className="text-ink-muted" data-testid="override-provenance">
                          {overrideProvenanceLabel(over.level, over.subject, provenanceCopy)}
                        </span>
                      </span>
                      <button
                        type="button"
                        className="underline text-teal text-xs"
                        disabled={busy}
                        onClick={() => void revoke(over.id, over.version)}
                      >
                        {a.insightsRevokeOverride}
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          );
        })}
      </div>
    );
  }

  const overridable = settingsRows.filter(
    (row) => row.override_levels.length > 0 && (settings.compliance_module_enabled || row.group !== "expiry"),
  );

  return (
    <div className="space-y-8 w-full min-w-0">
      <header className="space-y-2">
        <p className="text-sm">
          <Link href="/admin" className="underline underline-offset-2 text-teal hover:text-teal-deep">
            {a.backToConsole}
          </Link>
        </p>
        <ModuleTitle title={a.insightsAdminTitle} helpSlug="admin" helpAnchor="insights" />
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{a.insightsAdminSubtitle}</p>
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
      {stale ? (
        <button
          type="button"
          className="min-h-9 border border-line px-3 text-sm"
          onClick={() => void reload().then(() => setMessage(a.insightsReloaded))}
        >
          {a.insightsReload}
        </button>
      ) : null}
      {message ? <p className="vp-success text-sm font-medium">{message}</p> : null}

      {canConfigure ? <InsightsPhase7Panel /> : null}

      {canConfigure ? (
        <>
          <section id="insights" className="space-y-3">
            <h2 className="text-lg font-semibold tracking-tight">{a.insightsTileTitle}</h2>
            <p className="text-sm text-ink-muted max-w-3xl">{a.insightsTileHelp}</p>
            {renderSettingEditor([...MODULE_KEYS, ...RANGE_KEYS])}
          </section>

          <section id="balance-window" className="space-y-3">
            <h2 className="text-lg font-semibold tracking-tight">{a.trackingTitle}</h2>
            <p className="text-sm text-ink-muted max-w-3xl">{a.trackingHelp}</p>
            <form className="vp-tile grid gap-3 sm:grid-cols-2" onSubmit={(event) => void saveBalanceDefaults(event)}>
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.trackingGranularityLabel}</span>
                <select
                  className={fieldClass}
                  value={granularity}
                  disabled={busy}
                  onChange={(event) => setGranularity(event.target.value as TenantSettings["tracking_granularity"])}
                >
                  <option value="month">{a.trackingMonth}</option>
                  <option value="week">{a.trackingWeek}</option>
                </select>
              </label>
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.trackingLookbackLabel}</span>
                <input
                  type="number"
                  min={1}
                  max={24}
                  className={fieldClass}
                  value={lookback}
                  disabled={busy}
                  onChange={(event) => setLookback(event.target.value)}
                />
              </label>
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.trackingToleranceModeLabel}</span>
                <select
                  className={fieldClass}
                  value={tolMode}
                  disabled={busy}
                  onChange={(event) => setTolMode(event.target.value as TenantSettings["tracking_tolerance_mode"])}
                >
                  <option value="percent">{a.trackingModePercent}</option>
                  <option value="stddev">{a.trackingModeStddev}</option>
                </select>
              </label>
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.trackingToleranceValueLabel}</span>
                <input
                  className={fieldClass}
                  value={tolValue}
                  disabled={busy}
                  onChange={(event) => setTolValue(event.target.value)}
                />
              </label>
              <div className="sm:col-span-2">
                <button type="submit" className="min-h-9 bg-teal px-3 text-sm text-surface-raised disabled:opacity-60" disabled={busy}>
                  {a.trackingSave}
                </button>
              </div>
            </form>
            {renderSettingEditor(BALANCE_KEYS)}
          </section>

          {settings.compliance_module_enabled ? (
            <section id="expiry" className="space-y-3">
              <h2 className="text-lg font-semibold tracking-tight">{a.expiryExposureTitle}</h2>
              <p className="text-sm text-ink-muted max-w-3xl">{a.expiryExposureHelp}</p>
              {renderSettingEditor(EXPIRY_KEYS)}
            </section>
          ) : null}

          <section id="thresholds" className="space-y-3">
            <h2 className="text-lg font-semibold tracking-tight">{a.insightsThresholdsTitle}</h2>
            <p className="text-sm text-ink-muted max-w-3xl">{a.insightsThresholdsHelp}</p>
            {renderSettingEditor(THRESHOLD_KEYS)}
          </section>

          <section id="kpi-catalog" className="space-y-3">
            <h2 className="text-lg font-semibold tracking-tight">{a.insightsKpiTitle}</h2>
            <p className="text-sm text-ink-muted max-w-3xl">{a.insightsKpiHelp}</p>
            {renderSettingEditor(KPI_KEYS)}
          </section>

          <section id="landing" className="space-y-3">
            <h2 className="text-lg font-semibold tracking-tight">{a.insightsLandingTitle}</h2>
            <p className="text-sm text-ink-muted max-w-3xl">{a.insightsLandingHelp}</p>
            {renderSettingEditor(LANDING_KEYS)}
          </section>

          <section id="overrides" className="space-y-3">
            <h2 className="text-lg font-semibold tracking-tight">{a.insightsOverridesTitle}</h2>
            <p className="text-sm text-ink-muted max-w-3xl">{a.insightsOverridesHelp}</p>
            <form className="vp-tile grid gap-3 sm:grid-cols-2" onSubmit={(event) => void addOverride(event)}>
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.insightsOverrideKey}</span>
                <select
                  className={fieldClass}
                  value={overrideKey}
                  disabled={busy}
                  onChange={(event) => {
                    setOverrideKey(event.target.value);
                    const levels = byKey.get(event.target.value)?.override_levels ?? [];
                    if (levels.length) setOverrideLevel(levels[0]!);
                  }}
                >
                  {overridable.map((row) => (
                    <option key={row.key} value={row.key}>
                      {row.key}
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.insightsOverrideLevel}</span>
                <select
                  className={fieldClass}
                  value={overrideLevel}
                  disabled={busy}
                  onChange={(event) => setOverrideLevel(event.target.value)}
                >
                  {(byKey.get(overrideKey)?.override_levels ?? []).map((level) => (
                    <option key={level} value={level}>
                      {level}
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1 text-sm sm:col-span-2">
                <span className="font-medium">{a.insightsOverrideSubject}</span>
                <input
                  className={fieldClass}
                  value={overrideSubject}
                  disabled={busy}
                  onChange={(event) => setOverrideSubject(event.target.value)}
                  placeholder={a.insightsOverrideSubjectHelp}
                />
              </label>
              <label className="space-y-1 text-sm sm:col-span-2">
                <span className="font-medium">{a.insightsOverrideValue}</span>
                <input
                  className={fieldClass}
                  value={overrideValue}
                  disabled={busy}
                  onChange={(event) => setOverrideValue(event.target.value)}
                />
              </label>
              <div>
                <button type="submit" className="min-h-9 bg-teal px-3 text-sm text-surface-raised disabled:opacity-60" disabled={busy}>
                  {a.insightsAddOverride}
                </button>
              </div>
            </form>
          </section>
        </>
      ) : null}

      {canScope ? (
        <section id="insights-scope" className="space-y-3">
          <h2 className="text-lg font-semibold tracking-tight">{a.insightsScopeTitle}</h2>
          <p className="text-sm text-ink-muted max-w-3xl">{a.insightsScopeHelp}</p>
          <form className="vp-tile space-y-3" onSubmit={(event) => void saveScope(event)}>
            <label className="block space-y-1 text-sm">
              <span className="font-medium">{a.insightsScopePerson}</span>
              {users.length > 0 ? (
                <select
                  className={fieldClass}
                  value={scopeUserId}
                  disabled={busy}
                  onChange={(event) => void loadScope(event.target.value)}
                >
                  <option value="">{a.insightsScopePickPerson}</option>
                  {users.map((user) => (
                    <option key={user.id} value={user.id}>
                      {user.display_name || user.email}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  className={fieldClass}
                  value={scopeUserId}
                  disabled={busy}
                  placeholder={a.insightsScopeUserIdHelp}
                  onChange={(event) => setScopeUserId(event.target.value)}
                  onBlur={() => {
                    if (scopeUserId) void loadScope(scopeUserId);
                  }}
                />
              )}
            </label>
            {scopeUserId ? (
              <>
                <label className="block space-y-1 text-sm">
                  <span className="font-medium">{a.insightsScopeMode}</span>
                  <select
                    className={fieldClass}
                    value={scopeMode}
                    disabled={busy}
                    onChange={(event) => setScopeMode(event.target.value as ScopeMode)}
                  >
                    {SCOPE_MODES.map((mode) => (
                      <option key={mode} value={mode}>
                        {mode === "inherit_grants"
                          ? a.insightsScopeModeGrants
                          : mode === "tenant"
                            ? a.insightsScopeModeTenant
                            : a.insightsScopeModeRestricted}
                      </option>
                    ))}
                  </select>
                </label>
                {scopeMode === "restricted" ? (
                  <div className="space-y-2">
                    <p className="text-sm font-medium">{a.insightsScopeRules}</p>
                    <ul className="space-y-1 text-sm">
                      {draftRules.map((rule, index) => (
                        <li key={`${rule.dimension}-${rule.value}-${index}`} className="flex justify-between gap-2">
                          <span>
                            {rule.dimension}: {rule.value}
                          </span>
                          <button
                            type="button"
                            className="underline text-teal text-xs"
                            onClick={() => setDraftRules((prev) => prev.filter((_, i) => i !== index))}
                          >
                            {a.insightsScopeRemoveRule}
                          </button>
                        </li>
                      ))}
                    </ul>
                    <div className="grid gap-2 sm:grid-cols-3">
                      <select
                        className={fieldClass}
                        value={ruleDimension}
                        onChange={(event) => setRuleDimension(event.target.value)}
                      >
                        {SCOPE_DIMENSIONS.map((dimension) => (
                          <option key={dimension} value={dimension}>
                            {dimension}
                          </option>
                        ))}
                      </select>
                      <input
                        className={fieldClass}
                        value={ruleValue}
                        onChange={(event) => setRuleValue(event.target.value)}
                        placeholder={a.insightsScopeRuleValue}
                      />
                      <button
                        type="button"
                        className="min-h-9 border border-line px-3 text-sm"
                        onClick={() => {
                          if (!ruleValue.trim()) return;
                          setDraftRules((prev) => [...prev, { dimension: ruleDimension, value: ruleValue.trim() }]);
                          setRuleValue("");
                        }}
                      >
                        {a.insightsScopeAddRule}
                      </button>
                    </div>
                  </div>
                ) : null}
                <p className="text-sm text-ink-muted" data-testid="scope-preview">
                  {a.insightsScopePreview
                    .replace("{mode}", scopeMode)
                    .replace("{rules}", String(scopeMode === "restricted" ? draftRules.length : 0))}
                </p>
                <button type="submit" className="min-h-9 bg-teal px-3 text-sm text-surface-raised disabled:opacity-60" disabled={busy}>
                  {a.insightsScopeSave}
                </button>
              </>
            ) : null}
          </form>
        </section>
      ) : null}

      <section id="audit" className="space-y-3">
        <h2 className="text-lg font-semibold tracking-tight">{a.insightsAuditTitle}</h2>
        <p className="text-sm text-ink-muted max-w-3xl">{a.insightsAuditHelp}</p>
        {audit.length === 0 ? (
          <p className="text-sm text-ink-muted">{a.insightsAuditEmpty}</p>
        ) : (
          <ul className="space-y-2" data-testid="insights-audit-list">
            {audit.map((entry) => (
              <li key={entry.id} className="vp-tile text-sm space-y-1">
                <div className="flex flex-wrap justify-between gap-2">
                  <span className="font-medium">
                    {entry.setting_key ?? entry.aggregate_type}
                    {entry.action ? ` · ${entry.action}` : ""}
                  </span>
                  <span className="text-xs text-ink-muted tabular-nums">
                    {formatDateTime(entry.created_at, locale)}
                  </span>
                </div>
                <p className="text-xs text-ink-muted">
                  {a.insightsAuditActor.replace(
                    "{actor}",
                    entry.actor_user_id ? entry.actor_user_id.slice(0, 8) : a.insightsEmptyValue,
                  )}
                </p>
                <p className="text-sm" data-testid="audit-before-after">
                  {a.insightsWhatChanges
                    .replace("{before}", formatSettingValue(entry.before) || a.insightsEmptyValue)
                    .replace("{after}", formatSettingValue(entry.after) || a.insightsEmptyValue)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
