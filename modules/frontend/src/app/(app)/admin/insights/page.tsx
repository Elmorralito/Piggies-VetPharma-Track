"use client";

import { createQueryKeys, withIdempotency } from "@papita/web-core";
import { useQuery } from "@tanstack/react-query";
import { Select } from "@/components/Select";
import Link from "next/link";
import {
  FormEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { ModuleTitle } from "@/components/ModuleTitle";
import { InsightsPhase7Panel } from "./InsightsPhase7Panel";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { hasPermission, hasTenantAdmin } from "@/lib/acl";
import { apiFetch, formatApiError } from "@/lib/api";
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
import { balanceAlertMetricAvailable } from "@/lib/balanceCapabilities";
import type { TenantSettings } from "@/lib/types";

type DirectoryUser = { id: string; email: string; display_name: string | null; is_active: boolean };

const MODULE_KEYS = ["insights_module_enabled", "insights_cost_enabled"] as const;
const RANGE_KEYS = [
  "insights_default_range_days",
  "insights_default_bucket",
  "insights_max_range_days",
  "waste_rate_min_cost",
] as const;
/** Band lookback/tolerance are tenant_managed (Balance window form). Only alerting is catalog-editable here. */
const BALANCE_KEYS = ["tracking_metrics_alerting"] as const;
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

const fieldClass = "vp-input mt-1 w-full text-sm";
const AUTOSAVE_MS = 450;

type BalanceAutosaveDraft = {
  granularity: TenantSettings["tracking_granularity"];
  lookback: string;
  tolMode: TenantSettings["tracking_tolerance_mode"];
  tolValue: string;
};

function settingHeading(description: string, key: string): string {
  const first = description.split(/[.。]/u)[0]?.trim();
  return first || key;
}

/** Rest of the description after the title sentence; null when redundant. */
function settingHelp(description: string, heading: string): string | null {
  if (!description || description === heading || description === `${heading}.`) return null;
  if (description.startsWith(heading)) {
    const rest = description.slice(heading.length).replace(/^[.\s]+/u, "").trim();
    return rest || null;
  }
  return description;
}

function alertMetricChoices(
  choices: readonly string[] | null | undefined,
  tenant: TenantSettings,
): string[] {
  return (choices ?? []).filter((choice) => balanceAlertMetricAvailable(choice, tenant));
}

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

  const [scopeUserId, setScopeUserId] = useState("");
  const [scope, setScope] = useState<ScopeRow | null>(null);
  const [scopeMode, setScopeMode] = useState<ScopeMode>("inherit_grants");
  const [ruleDimension, setRuleDimension] = useState<string>("site");
  const [ruleValue, setRuleValue] = useState("");
  const [draftRules, setDraftRules] = useState<{ dimension: string; value: string }[]>([]);
  const [audit, setAudit] = useState<AuditEvent[]>([]);

  const usersDirectoryQueryKey = useMemo(
    () =>
      createQueryKeys({
        tenantId: auth.tenant_id,
        principalId: auth.user_id,
      })
        .resource("admin-users")
        .lists(),
    [auth.tenant_id, auth.user_id],
  );

  const usersDirectoryQuery = useQuery({
    queryKey: usersDirectoryQueryKey,
    enabled: canScope,
    retry: false,
    queryFn: async () => {
      try {
        const body = await apiFetch<{ items: DirectoryUser[] }>("admin/users");
        return (body.items ?? []).filter((user) => user.is_active);
      } catch {
        /* directory may be tenant_admin-only; scope still works with a pasted UUID */
        return [] as DirectoryUser[];
      }
    },
  });

  const users = usersDirectoryQuery.data ?? [];

  const byKey = useMemo(() => {
    const map = new Map<string, SettingRow>();
    for (const row of settingsRows) map.set(row.key, row);
    return map;
  }, [settingsRows]);
  const byKeyRef = useRef(byKey);
  byKeyRef.current = byKey;
  const draftsRef = useRef(drafts);
  draftsRef.current = drafts;
  const settingsRef = useRef(settings);
  settingsRef.current = settings;
  const saveTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  const balanceSaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  /** Latest catalog draft waiting to persist (key → raw draft). */
  const pendingCatalog = useRef<Record<string, string>>({});
  const pendingBalance = useRef<BalanceAutosaveDraft | null>(null);
  const catalogStaleTries = useRef<Record<string, number>>({});
  const pumpRunning = useRef(false);
  /** Serializes autosave + explicit admin mutations. */
  const saveMutex = useRef(Promise.resolve());
  const busyDepth = useRef(0);
  const pageLive = useRef(true);

  const beginBusy = useCallback(() => {
    busyDepth.current += 1;
    if (pageLive.current) setBusy(true);
  }, []);

  const endBusy = useCallback(() => {
    busyDepth.current = Math.max(0, busyDepth.current - 1);
    if (pageLive.current && busyDepth.current === 0) setBusy(false);
  }, []);

  const runExclusive = useCallback(<T,>(work: () => Promise<T>): Promise<T> => {
    const next = saveMutex.current.then(work, work);
    saveMutex.current = next.then(
      () => undefined,
      () => undefined,
    );
    return next;
  }, []);

  const reload = useCallback(async () => {
    if (!canConfigure && !canScope) return;
    setError(null);
    setStale(false);
    if (canConfigure) {
      const rows = await listInsightsSettings();
      setSettingsRows(rows);
      setDrafts((prev) => {
        const next: Record<string, string> = {};
        for (const row of rows) {
          if (row.tenant_managed) continue;
          let value = formatSettingValue(tenantEffectiveValue(row));
          if (row.key === "tracking_metrics_alerting") {
            const allowed = new Set(alertMetricChoices(row.choices, settingsRef.current));
            value = value
              .split(/[\s,]+/)
              .map((part) => part.trim())
              .filter((part) => allowed.has(part))
              .join(", ");
          }
          next[row.key] = value;
        }
        // Keep dirty local drafts that still have a debounce or queued persist.
        for (const [key, local] of Object.entries(prev)) {
          if (next[key] === undefined || local === next[key]) continue;
          if (pendingCatalog.current[key] !== undefined || saveTimers.current[key] !== undefined) {
            next[key] = local;
          }
        }
        return next;
      });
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
    // Don't clobber an in-progress Balance window edit when tenant settings refresh.
    if (pendingBalance.current || balanceSaveTimer.current) return;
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

  async function loadScope(userId: string) {
    setScopeUserId(userId);
    setScope(null);
    setDraftRules([]);
    if (!userId) return;
    beginBusy();
    setError(null);
    try {
      await runExclusive(async () => {
        const found = await getInsightsScope(userId);
        if (!pageLive.current) return;
        setScope(found);
        setScopeMode(found.mode as ScopeMode);
        setDraftRules(found.rules.map((rule) => ({ dimension: rule.dimension, value: rule.value })));
      });
    } catch (err) {
      if (pageLive.current) setError(formatApiError(err));
    } finally {
      endBusy();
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

  function balanceMatchesSettings(snapshot: BalanceAutosaveDraft, tenant: TenantSettings): boolean {
    const lookbackN = Math.min(24, Math.max(1, Math.trunc(Number(snapshot.lookback) || 3)));
    const tol = snapshot.tolValue.trim() || "25";
    return (
      snapshot.granularity === tenant.tracking_granularity &&
      lookbackN === tenant.tracking_lookback_periods &&
      snapshot.tolMode === tenant.tracking_tolerance_mode &&
      tol === tenant.tracking_tolerance_value
    );
  }

  const pumpAutosaves = useCallback(async () => {
    if (pumpRunning.current) return;
    pumpRunning.current = true;
    beginBusy();
    if (pageLive.current) {
      setError(null);
      setMessage(null);
    }
    let savedAny = false;
    try {
      await runExclusive(async () => {
        while (pageLive.current) {
          const catalogKeys = Object.keys(pendingCatalog.current);
          const balanceSnap = pendingBalance.current;
          if (catalogKeys.length === 0 && !balanceSnap) break;

          if (catalogKeys.length > 0) {
            const key = catalogKeys[0]!;
            const raw = pendingCatalog.current[key]!;
            delete pendingCatalog.current[key];
            const row = byKeyRef.current.get(key);
            if (!row || row.tenant_managed) continue;
            const before = formatSettingValue(tenantEffectiveValue(row));
            if (raw === before) {
              if (pageLive.current && draftsRef.current[key] === raw) setPreviewKey(null);
              continue;
            }
            if (pageLive.current) setPreviewKey(key);
            let value: unknown;
            try {
              value = parseDraftValue(row, raw);
            } catch {
              if (pageLive.current) {
                setError({
                  title: a.insightsInvalidDraftTitle,
                  guidance: a.insightsInvalidDraftGuidance,
                });
              }
              continue;
            }
            try {
              await withIdempotency((idempotencyKey) =>
                saveInsightsOverride(
                  {
                    key,
                    level: "tenant",
                    value,
                    expected_version: row.tenant?.version ?? null,
                  },
                  idempotencyKey,
                ),
              );
              delete catalogStaleTries.current[key];
              savedAny = true;
              await reload();
              // User kept editing this key during the request — re-queue latest draft.
              const latest = draftsRef.current[key];
              if (latest !== undefined && latest !== raw) {
                pendingCatalog.current[key] = latest;
              } else if (pageLive.current) {
                setPreviewKey(null);
              }
            } catch (err) {
              if (catchStale(err)) {
                const tries = (catalogStaleTries.current[key] ?? 0) + 1;
                catalogStaleTries.current[key] = tries;
                await reload();
                const latest = draftsRef.current[key] ?? raw;
                const refreshed = byKeyRef.current.get(key);
                const server = refreshed ? formatSettingValue(tenantEffectiveValue(refreshed)) : "";
                if (latest !== server && tries < 3) {
                  pendingCatalog.current[key] = latest;
                  continue;
                }
                break;
              }
              if (pageLive.current) setError(formatApiError(err));
              pendingCatalog.current[key] = draftsRef.current[key] ?? raw;
              break;
            }
            continue;
          }

          if (balanceSnap) {
            pendingBalance.current = null;
            if (balanceMatchesSettings(balanceSnap, settingsRef.current)) continue;
            const lookbackN = Math.min(
              24,
              Math.max(1, Math.trunc(Number(balanceSnap.lookback) || 3)),
            );
            const tol = balanceSnap.tolValue.trim() || "25";
            try {
              await withIdempotency((idempotencyKey) =>
                apiFetch<TenantSettings>("tenant/settings", {
                  method: "PATCH",
                  idempotencyKey,
                  body: {
                    tracking_granularity: balanceSnap.granularity,
                    tracking_lookback_periods: lookbackN,
                    tracking_tolerance_mode: balanceSnap.tolMode,
                    tracking_tolerance_value: tol,
                  },
                }),
              );
              savedAny = true;
              await refreshSettings();
            } catch (err) {
              if (pageLive.current) setError(formatApiError(err));
              if (!pendingBalance.current) pendingBalance.current = balanceSnap;
              break;
            }
          }
        }
      });
      if (pageLive.current && savedAny) setMessage(a.settingsSaved);
    } finally {
      pumpRunning.current = false;
      endBusy();
      if (
        pageLive.current &&
        (Object.keys(pendingCatalog.current).length > 0 || pendingBalance.current)
      ) {
        void pumpAutosaves();
      }
    }
    // catchStale uses admin copy; intentional
    // eslint-disable-next-line react-hooks/exhaustive-deps -- autosave pump
  }, [
    a.insightsInvalidDraftGuidance,
    a.insightsInvalidDraftTitle,
    a.settingsSaved,
    beginBusy,
    endBusy,
    refreshSettings,
    reload,
    runExclusive,
  ]);

  function queueSettingAutosave(key: string, nextDraft: string, immediate = false) {
    setDrafts((prev) => ({ ...prev, [key]: nextDraft }));
    setPreviewKey(key);
    const row = byKeyRef.current.get(key);
    const before = row ? formatSettingValue(tenantEffectiveValue(row)) : "";
    if (nextDraft === before) {
      const pending = saveTimers.current[key];
      if (pending) clearTimeout(pending);
      delete saveTimers.current[key];
      delete pendingCatalog.current[key];
      setPreviewKey(null);
      return;
    }
    const pending = saveTimers.current[key];
    if (pending) clearTimeout(pending);
    const run = () => {
      delete saveTimers.current[key];
      pendingCatalog.current[key] = draftsRef.current[key] ?? nextDraft;
      void pumpAutosaves();
    };
    if (immediate) run();
    else saveTimers.current[key] = setTimeout(run, AUTOSAVE_MS);
  }

  const balanceDraft = useRef<BalanceAutosaveDraft>({
    granularity,
    lookback,
    tolMode,
    tolValue,
  });
  balanceDraft.current = { granularity, lookback, tolMode, tolValue };

  function queueBalanceAutosave(next: Partial<BalanceAutosaveDraft>) {
    if (next.granularity !== undefined) setGranularity(next.granularity);
    if (next.lookback !== undefined) setLookback(next.lookback);
    if (next.tolMode !== undefined) setTolMode(next.tolMode);
    if (next.tolValue !== undefined) setTolValue(next.tolValue);
    const snapshot = { ...balanceDraft.current, ...next };
    balanceDraft.current = snapshot;
    if (balanceMatchesSettings(snapshot, settingsRef.current)) {
      if (balanceSaveTimer.current) clearTimeout(balanceSaveTimer.current);
      balanceSaveTimer.current = null;
      pendingBalance.current = null;
      return;
    }
    if (balanceSaveTimer.current) clearTimeout(balanceSaveTimer.current);
    balanceSaveTimer.current = setTimeout(() => {
      balanceSaveTimer.current = null;
      pendingBalance.current = balanceDraft.current;
      void pumpAutosaves();
    }, AUTOSAVE_MS);
  }

  useEffect(() => {
    pageLive.current = true;
    const timers = saveTimers.current;
    return () => {
      pageLive.current = false;
      for (const timer of Object.values(timers)) clearTimeout(timer);
      if (balanceSaveTimer.current) clearTimeout(balanceSaveTimer.current);
    };
  }, []);

  async function addOverride(event: FormEvent) {
    event.preventDefault();
    const row = byKey.get(overrideKey);
    if (!row) return;
    beginBusy();
    setError(null);
    setMessage(null);
    try {
      await runExclusive(async () => {
        const value = parseDraftValue(row, overrideValue);
        await withIdempotency((idempotencyKey) =>
          saveInsightsOverride(
            {
              key: overrideKey,
              level: overrideLevel,
              subject: overrideSubject,
              value,
            },
            idempotencyKey,
          ),
        );
        setOverrideSubject("");
        setOverrideValue("");
        await reload();
        if (pageLive.current) setMessage(a.insightsOverrideSaved);
      });
    } catch (err) {
      if (!catchStale(err) && pageLive.current) setError(formatApiError(err));
    } finally {
      endBusy();
    }
  }

  async function revoke(id: string, version: number) {
    beginBusy();
    setError(null);
    setMessage(null);
    try {
      await runExclusive(async () => {
        await withIdempotency((idempotencyKey) =>
          revokeInsightsOverride(id, version, idempotencyKey),
        );
        await reload();
        if (pageLive.current) setMessage(a.insightsOverrideRevoked);
      });
    } catch (err) {
      if (!catchStale(err) && pageLive.current) setError(formatApiError(err));
    } finally {
      endBusy();
    }
  }

  async function saveScope(event: FormEvent) {
    event.preventDefault();
    if (!scopeUserId) return;
    beginBusy();
    setError(null);
    setMessage(null);
    try {
      await runExclusive(async () => {
        const saved = await withIdempotency((idempotencyKey) =>
          replaceInsightsScope(
            scopeUserId,
            {
              mode: scopeMode,
              rules: scopeMode === "restricted" ? draftRules : [],
              expected_version: scope?.version ?? 0,
            },
            idempotencyKey,
          ),
        );
        if (!pageLive.current) return;
        setScope(saved);
        setScopeMode(saved.mode as ScopeMode);
        setDraftRules(saved.rules.map((rule) => ({ dimension: rule.dimension, value: rule.value })));
        setMessage(a.insightsScopeSaved);
      });
    } catch (err) {
      if (!catchStale(err) && pageLive.current) setError(formatApiError(err));
    } finally {
      endBusy();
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
      <div className="vp-insights-admin__settings">
        {keys.map((key) => {
          const row = byKey.get(key);
          if (!row || row.tenant_managed) return null;
          const draft = drafts[key] ?? "";
          const before = formatSettingValue(tenantEffectiveValue(row));
          const showPreview = previewKey === key && draft !== before;
          const heading = settingHeading(row.description, key);
          const help = settingHelp(row.description, heading);
          const choiceSetOptions =
            key === "tracking_metrics_alerting"
              ? alertMetricChoices(row.choices, settings)
              : (row.choices ?? []);
          return (
            <div key={key} className="vp-insights-admin__setting" id={`setting-${key}`}>
              <div className="vp-insights-admin__setting-copy">
                <strong>{heading}</strong>
                {help ? <p className="vp-insights-admin__setting-help">{help}</p> : null}
                <span className="vp-insights-admin__setting-meta">
                  <span className="code">{key}</span>
                  {row.group ? ` · ${row.group}` : ""}
                </span>
              </div>
              <div className="vp-insights-admin__setting-control">
                {row.kind === "bool" || row.kind === "choice" ? (
                  <Select
                    className={fieldClass}
                    value={draft}
                    aria-label={heading}
                    onChange={(event) => queueSettingAutosave(key, event.target.value, true)}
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
                  </Select>
                ) : row.kind === "choice_set" ? (
                  choiceSetOptions.length === 0 ? (
                    <p className="text-sm text-ink-muted m-0">{a.insightsAlertMetricsUnavailable}</p>
                  ) : (
                    <fieldset className="space-y-0.5 m-0 p-0 border-0">
                      <legend className="sr-only">{heading}</legend>
                      {choiceSetOptions.map((choice) => {
                        const selected = new Set(
                          draft
                            .split(/[\s,]+/)
                            .map((part) => part.trim())
                            .filter((part) => choiceSetOptions.includes(part)),
                        );
                        return (
                          <label key={choice} className="flex items-center gap-2 text-sm min-h-8">
                            <input
                              type="checkbox"
                              checked={selected.has(choice)}
                              onChange={(event) => {
                                const next = new Set(selected);
                                if (event.target.checked) next.add(choice);
                                else next.delete(choice);
                                const ordered = choiceSetOptions.filter((item) => next.has(item));
                                queueSettingAutosave(key, ordered.join(", "), true);
                              }}
                            />
                            <span>{choice}</span>
                          </label>
                        );
                      })}
                    </fieldset>
                  )
                ) : row.kind === "string_map" || row.kind === "ordered_choice_list" ? (
                  <textarea
                    className={`${fieldClass} min-h-16 font-mono text-xs`}
                    value={draft}
                    aria-label={heading}
                    spellCheck={false}
                    onChange={(event) => queueSettingAutosave(key, event.target.value)}
                  />
                ) : (
                  <input
                    className={fieldClass}
                    value={draft}
                    aria-label={heading}
                    onChange={(event) => queueSettingAutosave(key, event.target.value)}
                  />
                )}
                {showPreview ? (
                  <p className="vp-insights-admin__diff" data-testid={`preview-${key}`}>
                    {a.insightsWhatChanges
                      .replace("{before}", before || a.insightsEmptyValue)
                      .replace("{after}", draft || a.insightsEmptyValue)}
                  </p>
                ) : null}
              </div>
              {row.overrides.length > 0 ? (
                <ul className="vp-insights-admin__overrides">
                  {row.overrides.map((over) => (
                    <li
                      key={over.id}
                      className="flex flex-wrap items-center justify-between gap-2 text-sm"
                      data-testid={`override-${over.key}-${over.level}`}
                    >
                      <span>
                        <span className="font-medium tabular-nums">{formatSettingValue(over.value)}</span>
                        {" · "}
                        <span className="text-ink-muted" data-testid="override-provenance">
                          {overrideProvenanceLabel(over.level, over.subject, provenanceCopy)}
                        </span>
                      </span>
                      <button
                        type="button"
                        className="underline text-teal text-xs underline-offset-2"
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

  function Section({
    id,
    title,
    help,
    children,
  }: {
    id: string;
    title: string;
    help: string;
    children: ReactNode;
  }) {
    return (
      <section id={id} className="vp-insights-admin__section">
        <header className="vp-insights-admin__section-head">
          <h2>{title}</h2>
          <p>{help}</p>
        </header>
        {children}
      </section>
    );
  }

  const overridable = settingsRows.filter(
    (row) => row.override_levels.length > 0 && (settings.compliance_module_enabled || row.group !== "expiry"),
  );

  const jumpLinks = [
    canConfigure ? { href: "#insights-phase7", label: t.insights.reportingCurrency } : null,
    canConfigure ? { href: "#insights", label: a.insightsTileTitle } : null,
    canConfigure ? { href: "#balance-window", label: a.trackingTitle } : null,
    canConfigure && settings.compliance_module_enabled
      ? { href: "#expiry", label: a.expiryExposureTitle }
      : null,
    canConfigure ? { href: "#thresholds", label: a.insightsThresholdsTitle } : null,
    canConfigure ? { href: "#kpi-catalog", label: a.insightsKpiTitle } : null,
    canConfigure ? { href: "#landing", label: a.insightsLandingTitle } : null,
    canConfigure ? { href: "#overrides", label: a.insightsOverridesTitle } : null,
    canScope ? { href: "#insights-scope", label: a.insightsScopeTitle } : null,
    { href: "#audit", label: a.insightsAuditTitle },
  ].filter((item): item is { href: string; label: string } => Boolean(item));

  return (
    <div className="vp-insights-admin w-full min-w-0">
      <header className="space-y-1">
        <p className="text-sm m-0">
          <Link href="/admin" className="underline underline-offset-2 text-teal hover:text-teal-deep">
            {a.backToConsole}
          </Link>
        </p>
        <ModuleTitle title={a.insightsAdminTitle} helpSlug="admin" helpAnchor="insights" />
        <p className="text-ink-muted text-sm leading-snug max-w-3xl text-pretty m-0">{a.insightsAdminSubtitle}</p>
      </header>

      {error || stale || message || busy ? (
        <div className="vp-insights-admin__status" aria-live="polite">
          {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}
          {stale ? (
            <button
              type="button"
              className="vp-btn-ghost border border-line px-3 text-sm"
              onClick={() => void reload().then(() => setMessage(a.insightsReloaded))}
            >
              {a.insightsReload}
            </button>
          ) : null}
          {message ? <p className="vp-success text-sm font-medium m-0">{message}</p> : null}
          {busy ? <p className="text-sm text-ink-muted m-0">{a.insightsAdminBusy}</p> : null}
        </div>
      ) : null}

      {jumpLinks.length > 1 ? (
        <div className="vp-insights-admin__nav-wrap">
          <span className="vp-insights-admin__nav-label">{a.insightsAdminOnThisPage}</span>
          <nav className="vp-insights-admin__nav" aria-label={a.insightsAdminNavAria}>
            {jumpLinks.map((link) => (
              <a key={link.href} href={link.href} className="vp-insights-admin__nav-link">
                {link.label}
              </a>
            ))}
          </nav>
        </div>
      ) : null}

      {canConfigure ? <InsightsPhase7Panel /> : null}

      {canConfigure ? (
        <>
          <Section id="insights" title={a.insightsTileTitle} help={a.insightsTileHelp}>
            {renderSettingEditor([...MODULE_KEYS, ...RANGE_KEYS])}
          </Section>

          <Section id="balance-window" title={a.trackingTitle} help={a.trackingHelp}>
            <div className="vp-insights-admin__form vp-insights-admin__form--2">
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.trackingGranularityLabel}</span>
                <Select
                  className={fieldClass}
                  value={granularity}
                  onChange={(event) =>
                    queueBalanceAutosave({
                      granularity: event.target.value as TenantSettings["tracking_granularity"],
                    })
                  }
                >
                  <option value="month">{a.trackingMonth}</option>
                  <option value="week">{a.trackingWeek}</option>
                </Select>
              </label>
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.trackingLookbackLabel}</span>
                <input
                  type="number"
                  min={1}
                  max={24}
                  className={fieldClass}
                  value={lookback}
                  onChange={(event) => queueBalanceAutosave({ lookback: event.target.value })}
                />
              </label>
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.trackingToleranceModeLabel}</span>
                <Select
                  className={fieldClass}
                  value={tolMode}
                  onChange={(event) =>
                    queueBalanceAutosave({
                      tolMode: event.target.value as TenantSettings["tracking_tolerance_mode"],
                    })
                  }
                >
                  <option value="percent">{a.trackingModePercent}</option>
                  <option value="stddev">{a.trackingModeStddev}</option>
                </Select>
              </label>
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.trackingToleranceValueLabel}</span>
                <input
                  className={fieldClass}
                  value={tolValue}
                  onChange={(event) => queueBalanceAutosave({ tolValue: event.target.value })}
                />
              </label>
            </div>
            {renderSettingEditor(BALANCE_KEYS)}
          </Section>

          {settings.compliance_module_enabled ? (
            <Section id="expiry" title={a.expiryExposureTitle} help={a.expiryExposureHelp}>
              {renderSettingEditor(EXPIRY_KEYS)}
            </Section>
          ) : null}

          <Section id="thresholds" title={a.insightsThresholdsTitle} help={a.insightsThresholdsHelp}>
            {renderSettingEditor(THRESHOLD_KEYS)}
          </Section>

          <Section id="kpi-catalog" title={a.insightsKpiTitle} help={a.insightsKpiHelp}>
            {renderSettingEditor(KPI_KEYS)}
          </Section>

          <Section id="landing" title={a.insightsLandingTitle} help={a.insightsLandingHelp}>
            {renderSettingEditor(LANDING_KEYS)}
          </Section>

          <Section id="overrides" title={a.insightsOverridesTitle} help={a.insightsOverridesHelp}>
            <form
              className="vp-insights-admin__form vp-insights-admin__form--2"
              onSubmit={(event) => void addOverride(event)}
            >
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.insightsOverrideKey}</span>
                <Select keepOrder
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
                      {settingHeading(row.description, row.key)}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="space-y-1 text-sm">
                <span className="font-medium">{a.insightsOverrideLevel}</span>
                <Select keepOrder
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
                </Select>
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
              <div className="vp-insights-admin__actions sm:col-span-2">
                <button type="submit" className="vp-btn-primary min-h-9 px-3 text-sm disabled:opacity-60" disabled={busy}>
                  {a.insightsAddOverride}
                </button>
              </div>
            </form>
          </Section>
        </>
      ) : null}

      {canScope ? (
        <Section id="insights-scope" title={a.insightsScopeTitle} help={a.insightsScopeHelp}>
          <form className="vp-insights-admin__form" onSubmit={(event) => void saveScope(event)}>
            <label className="block space-y-1 text-sm">
              <span className="font-medium">{a.insightsScopePerson}</span>
              {users.length > 0 ? (
                <Select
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
                </Select>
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
                  <Select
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
                  </Select>
                </label>
                {scopeMode === "restricted" ? (
                  <div className="space-y-2">
                    <p className="text-sm font-medium m-0">{a.insightsScopeRules}</p>
                    <ul className="space-y-1 text-sm m-0 pl-0 list-none">
                      {draftRules.map((rule, index) => (
                        <li key={`${rule.dimension}-${rule.value}-${index}`} className="flex justify-between gap-2 min-h-9 items-center">
                          <span>
                            <span className="code">{rule.dimension}</span>: {rule.value}
                          </span>
                          <button
                            type="button"
                            className="underline text-teal text-xs underline-offset-2"
                            onClick={() => setDraftRules((prev) => prev.filter((_, i) => i !== index))}
                          >
                            {a.insightsScopeRemoveRule}
                          </button>
                        </li>
                      ))}
                    </ul>
                    <div className="grid gap-2 sm:grid-cols-3">
                      <Select
                        className={fieldClass}
                        value={ruleDimension}
                        onChange={(event) => setRuleDimension(event.target.value)}
                      >
                        {SCOPE_DIMENSIONS.map((dimension) => (
                          <option key={dimension} value={dimension}>
                            {dimension}
                          </option>
                        ))}
                      </Select>
                      <input
                        className={fieldClass}
                        value={ruleValue}
                        onChange={(event) => setRuleValue(event.target.value)}
                        placeholder={a.insightsScopeRuleValue}
                      />
                      <button
                        type="button"
                        className="vp-btn-ghost border border-line min-h-9 px-3 text-sm"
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
                <p className="text-sm text-ink-muted m-0" data-testid="scope-preview">
                  {a.insightsScopePreview
                    .replace("{mode}", scopeMode)
                    .replace("{rules}", String(scopeMode === "restricted" ? draftRules.length : 0))}
                </p>
                <div className="vp-insights-admin__actions">
                  <button type="submit" className="vp-btn-primary min-h-9 px-3 text-sm disabled:opacity-60" disabled={busy}>
                    {a.insightsScopeSave}
                  </button>
                </div>
              </>
            ) : null}
          </form>
        </Section>
      ) : null}

      <Section id="audit" title={a.insightsAuditTitle} help={a.insightsAuditHelp}>
        {audit.length === 0 ? (
          <p className="text-sm text-ink-muted m-0">{a.insightsAuditEmpty}</p>
        ) : (
          <ul className="vp-insights-admin__audit" data-testid="insights-audit-list">
            {audit.map((entry) => (
              <li key={entry.id} className="vp-insights-admin__audit-item text-sm space-y-1">
                <div className="flex flex-wrap justify-between gap-2">
                  <span className="font-medium">
                    <span className="code">{entry.setting_key ?? entry.aggregate_type}</span>
                    {entry.action ? ` · ${entry.action}` : ""}
                  </span>
                  <span className="text-xs text-ink-muted tabular-nums">
                    {formatDateTime(entry.created_at, locale)}
                  </span>
                </div>
                <p className="text-xs text-ink-muted m-0">
                  {a.insightsAuditActor.replace(
                    "{actor}",
                    entry.actor_user_id ? entry.actor_user_id.slice(0, 8) : a.insightsEmptyValue,
                  )}
                </p>
                <p className="text-sm m-0" data-testid="audit-before-after">
                  {a.insightsWhatChanges
                    .replace("{before}", formatSettingValue(entry.before) || a.insightsEmptyValue)
                    .replace("{after}", formatSettingValue(entry.after) || a.insightsEmptyValue)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
