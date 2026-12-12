"use client";


import { Select } from "@/components/Select";
import { FormEvent, useMemo, useState } from "react";

import { DetailDialog } from "@/components/DetailDialog";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { dashboardTabEnabled } from "@/lib/dashboardTabs";
import { cutOfRange, monthCuts } from "@/lib/monthCuts";
import { stageLabel, type ProductionStage } from "@/lib/productionStage";
import type {
  SiteNode,
  TenantSettings,
  TrackingGranularity,
  TrackingToleranceMode,
} from "@/lib/types";

import {
  ChartWindow,
  type MonthSpan,
  type WindowPreset,
} from "./balance/ChartWindow";
import { periodStartIso, shiftPeriodIso } from "./balance/PurchaseChart";

const fieldClass = "vp-input w-full min-h-10 px-2.5 py-2 text-base sm:text-sm";

export type DeepAnalysisConfig = {
  site_id?: string[];
  barn_id?: string[];
  stage_id?: string[];
  from?: string;
  to?: string;
  bucket?: string;
  cover_min_days?: number;
  cover_max_days?: number;
  cover_basis?: string;
  force_refresh?: boolean;
};

type ReportKey =
  | "overview"
  | "purchasing"
  | "monthly"
  | "stock"
  | "waste"
  | "expiry"
  | "balance";

export type DeepAnalysisInitial = {
  siteId: string;
  barnId: string;
  stageId: string;
  from: string;
  to: string;
  coverMin: string;
  coverMax: string;
  coverBasis: string;
};

type FormProps = {
  onRun: (config: DeepAnalysisConfig) => void;
  loading: boolean;
  sites: SiteNode[];
  stages: ProductionStage[];
  settings: TenantSettings;
  initial: DeepAnalysisInitial;
  /** When set, shows a secondary dismiss control (dialog mode). */
  onCancel?: () => void;
};

type DialogProps = FormProps & {
  open: boolean;
  onClose: () => void;
};

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function deriveWindowRange(
  preset: WindowPreset,
  monthCount: MonthSpan,
  rangeFrom: string,
  rangeTo: string,
  lookback: number,
  granularity: TrackingGranularity,
): { from?: string; to?: string } {
  const to = todayIso();
  if (preset === "range" && rangeFrom && rangeTo && rangeFrom <= rangeTo) {
    return { from: rangeFrom, to: rangeTo };
  }
  if (preset === "day" || preset === "week" || preset === "month") {
    const count =
      preset === "month" && monthCount
        ? Number(monthCount)
        : Math.max(1, lookback);
    const unit = preset === "day" ? "week" : preset;
    const start = periodStartIso(
      to,
      unit === "week" || unit === "month" ? unit : "week",
    );
    return {
      from: shiftPeriodIso(
        start,
        unit === "week" || unit === "month" ? unit : "week",
        -count,
      ),
      to,
    };
  }
  // Alert / empty: lookback periods from tenant tracking defaults.
  const current = periodStartIso(to, granularity);
  return {
    from: shiftPeriodIso(current, granularity, -Math.max(1, lookback)),
    to,
  };
}

export function DeepAnalysisForm({
  onRun,
  loading,
  sites,
  stages,
  settings,
  initial,
  onCancel,
}: FormProps) {
  const t = useMessages();
  const copy = t.insights;
  const admin = t.admin;
  const tt = t.tracking;
  const { locale } = useLocale();

  const [siteId, setSiteId] = useState(initial.siteId);
  const [barnId, setBarnId] = useState(initial.barnId);
  const [stageId, setStageId] = useState(initial.stageId);
  const [from, setFrom] = useState(initial.from);
  const [to, setTo] = useState(initial.to);
  const [coverMin, setCoverMin] = useState(initial.coverMin);
  const [coverMax, setCoverMax] = useState(initial.coverMax);
  const [coverBasis, setCoverBasis] = useState(initial.coverBasis);
  const [forceRefresh, setForceRefresh] = useState(false);

  const [trackingGranularity, setTrackingGranularity] =
    useState<TrackingGranularity>(settings.tracking_granularity);
  const [trackingLookback, setTrackingLookback] = useState(
    String(settings.tracking_lookback_periods),
  );
  const [trackingMode, setTrackingMode] = useState<TrackingToleranceMode>(
    settings.tracking_tolerance_mode,
  );
  const [trackingValue, setTrackingValue] = useState(
    String(settings.tracking_tolerance_value),
  );
  const [windowPreset, setWindowPreset] = useState<WindowPreset>("");
  const [monthCount, setMonthCount] = useState<MonthSpan>("3");
  const [rangeFrom, setRangeFrom] = useState("");
  const [rangeTo, setRangeTo] = useState("");
  const [chartBucket, setChartBucket] = useState<"" | "day" | "week" | "month">(
    "",
  );

  const barns = useMemo(() => {
    const list = sites.flatMap((site) =>
      site.barns.map((barn) => ({
        id: barn.id,
        siteId: site.id,
        label: `${site.code} / ${barn.code} · ${barn.name}`,
      })),
    );
    return siteId ? list.filter((barn) => barn.siteId === siteId) : list;
  }, [sites, siteId]);

  const activeReports = useMemo(() => {
    const rows: { key: ReportKey; label: string; href: string }[] = [
      { key: "overview", label: copy.overview, href: "/insights" },
      {
        key: "purchasing",
        label: copy.purchasing,
        href: "/insights/purchasing",
      },
      { key: "monthly", label: copy.monthly, href: "/insights/monthly" },
      { key: "stock", label: copy.stock, href: "/insights/stock" },
      { key: "waste", label: copy.waste, href: "/insights/waste" },
      { key: "expiry", label: copy.expiry, href: "/insights/expiry" },
      { key: "balance", label: copy.balance, href: "/insights/balance" },
    ];
    return rows.filter(
      (row) =>
        dashboardTabEnabled(row.href, settings) &&
        (row.key !== "expiry" || settings.compliance_module_enabled),
    );
  }, [copy, settings]);

  const stockEnabled = activeReports.some((r) => r.key === "stock");
  const balanceEnabled = activeReports.some((r) => r.key === "balance");
  const cuts = monthCuts(new Date());

  function submit(event: FormEvent) {
    event.preventDefault();
    if (loading) return;

    let nextFrom = from.trim() || undefined;
    let nextTo = to.trim() || undefined;
    let bucket: string | undefined;

    if (balanceEnabled && (!nextFrom || !nextTo)) {
      const lookback = Math.min(
        24,
        Math.max(1, Math.trunc(Number(trackingLookback) || 3)),
      );
      const derived = deriveWindowRange(
        windowPreset,
        monthCount,
        rangeFrom,
        rangeTo,
        lookback,
        trackingGranularity,
      );
      nextFrom = derived.from;
      nextTo = derived.to;
      if (chartBucket) bucket = chartBucket;
      else if (trackingGranularity === "week") bucket = "week";
      else bucket = "month";
    }

    const config: DeepAnalysisConfig = {};
    if (siteId) config.site_id = [siteId];
    if (barnId) config.barn_id = [barnId];
    if (stageId) config.stage_id = [stageId];
    if (nextFrom) config.from = nextFrom;
    if (nextTo) config.to = nextTo;
    if (bucket) config.bucket = bucket;
    if (stockEnabled) {
      const min = Number(coverMin);
      const max = Number(coverMax);
      if (coverMin.trim() && Number.isFinite(min))
        config.cover_min_days = Math.trunc(min);
      if (coverMax.trim() && Number.isFinite(max))
        config.cover_max_days = Math.trunc(max);
      if (coverBasis.trim()) config.cover_basis = coverBasis.trim();
    }
    if (forceRefresh) config.force_refresh = true;
    onRun(config);
  }

  return (
    <form onSubmit={submit} className="space-y-5 text-sm">
      <p className="text-ink-muted text-pretty">
        {copy.deepAnalysisDialogHelp}
      </p>

      <section className="space-y-2" aria-label={copy.deepAnalysisReportsLabel}>
        <h3 className="font-medium text-ink">
          {copy.deepAnalysisReportsLabel}
        </h3>
        <p className="text-xs text-ink-muted text-pretty">
          {copy.deepAnalysisReportsHelp}
        </p>
        <ul className="flex flex-wrap gap-1.5">
          {activeReports.map((report) => (
            <li
              key={report.key}
              className="inline-flex items-center border border-teal/50 bg-teal-soft/40 px-2 py-0.5 text-xs font-medium text-teal-deep"
            >
              {report.label}
            </li>
          ))}
        </ul>
      </section>

      <section
        className="grid grid-cols-2 items-end gap-3 sm:flex sm:flex-wrap sm:gap-x-4"
        aria-label={copy.filters}
      >
        <label className="col-span-2 min-w-0 space-y-1 sm:w-52">
          <span className="block font-medium">{copy.site}</span>
          <Select
            className={fieldClass}
            value={siteId}
            onChange={(e) => {
              setSiteId(e.target.value);
              setBarnId("");
            }}
          >
            <option value="">{copy.allSites}</option>
            {sites.map((site) => (
              <option key={site.id} value={site.id}>
                {site.code} · {site.name}
              </option>
            ))}
          </Select>
        </label>
        <label className="col-span-2 min-w-0 space-y-1 sm:w-52">
          <span className="block font-medium">{copy.barn}</span>
          <Select
            className={fieldClass}
            value={barnId}
            onChange={(e) => setBarnId(e.target.value)}
          >
            <option value="">{copy.allBarns}</option>
            {barns.map((barn) => (
              <option key={barn.id} value={barn.id}>
                {barn.label}
              </option>
            ))}
          </Select>
        </label>
        <label className="col-span-2 min-w-0 space-y-1 sm:w-44">
          <span className="block font-medium">{copy.stage}</span>
          <Select
            className={fieldClass}
            value={stageId}
            onChange={(e) => setStageId(e.target.value)}
          >
            <option value="">{copy.allStages}</option>
            {stages.map((stage) => (
              <option key={stage.id} value={stage.id}>
                {stage.code} · {stageLabel(stage, locale)}
              </option>
            ))}
          </Select>
        </label>
        <label className="col-span-2 min-w-0 space-y-1 sm:w-52">
          <span className="block font-medium">{copy.cutLabel}</span>
          <Select
            className={fieldClass}
            value={cutOfRange(from, to, new Date())}
            onChange={(event) => {
              const cut = cuts.find((row) => row.key === event.target.value);
              if (!cut) return;
              setFrom(cut.from);
              setTo(cut.to);
            }}
          >
            <option value="">{copy.cutCustom}</option>
            {cuts.map((cut) => (
              <option key={cut.key} value={cut.key}>
                {cut.key} · {cut.open ? copy.cutOpen : copy.cutClosed}
              </option>
            ))}
          </Select>
        </label>
        <label className="min-w-0 space-y-1 sm:w-36">
          <span className="block font-medium">{copy.from}</span>
          <input
            type="date"
            className={fieldClass}
            value={from}
            onChange={(e) => setFrom(e.target.value)}
          />
        </label>
        <label className="min-w-0 space-y-1 sm:w-36">
          <span className="block font-medium">{copy.to}</span>
          <input
            type="date"
            className={fieldClass}
            value={to}
            onChange={(e) => setTo(e.target.value)}
          />
        </label>
      </section>

      {stockEnabled ? (
        <section
          className="grid grid-cols-2 items-end gap-3 sm:flex sm:flex-wrap sm:gap-x-4 border-t border-line/70 pt-4"
          aria-label={copy.scenarioTitle}
        >
          <p className="col-span-2 basis-full text-xs text-ink-muted text-pretty">
            {copy.scenarioHelp}
          </p>
          <label className="min-w-0 space-y-1 sm:w-36">
            <span className="block font-medium">{copy.scenarioMin}</span>
            <input
              type="number"
              min="0"
              className={fieldClass}
              value={coverMin}
              onChange={(e) => setCoverMin(e.target.value)}
            />
          </label>
          <label className="min-w-0 space-y-1 sm:w-36">
            <span className="block font-medium">{copy.scenarioMax}</span>
            <input
              type="number"
              min="0"
              className={fieldClass}
              value={coverMax}
              onChange={(e) => setCoverMax(e.target.value)}
            />
          </label>
          <label className="min-w-0 space-y-1 sm:w-44">
            <span className="block font-medium">{copy.scenarioBasis}</span>
            <Select keepOrder
              className={fieldClass}
              value={coverBasis}
              onChange={(e) => setCoverBasis(e.target.value)}
            >
              <option value="">{copy.scenarioBasisDefault}</option>
              <option value="trailing">{copy.scenarioBasisTrailing}</option>
              <option value="window">{copy.scenarioBasisWindow}</option>
              <option value="policy">{copy.scenarioBasisPolicy}</option>
            </Select>
          </label>
        </section>
      ) : null}

      {balanceEnabled ? (
        <section
          className="space-y-3 border-t border-line/70 pt-4"
          aria-label={copy.deepAnalysisBalanceLabel}
        >
          <h3 className="font-medium text-ink">
            {copy.deepAnalysisBalanceLabel}
          </h3>
          <p className="text-xs text-ink-muted text-pretty">
            {copy.deepAnalysisBalanceHelp}
          </p>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="space-y-1">
              <span className="block font-medium">
                {admin.trackingGranularityLabel}
              </span>
              <Select keepOrder
                className={fieldClass}
                value={trackingGranularity}
                onChange={(e) =>
                  setTrackingGranularity(e.target.value as TrackingGranularity)
                }
              >
                <option value="month">{admin.trackingMonth}</option>
                <option value="week">{admin.trackingWeek}</option>
              </Select>
            </label>
            <label className="space-y-1">
              <span className="block font-medium">
                {admin.trackingLookbackLabel}
              </span>
              <input
                type="number"
                min="1"
                max="24"
                step="1"
                className={fieldClass}
                value={trackingLookback}
                onChange={(e) => setTrackingLookback(e.target.value)}
              />
            </label>
            <label className="space-y-1">
              <span className="block font-medium">
                {admin.trackingToleranceModeLabel}
              </span>
              <Select
                className={fieldClass}
                value={trackingMode}
                onChange={(e) =>
                  setTrackingMode(e.target.value as TrackingToleranceMode)
                }
              >
                <option value="percent">{admin.trackingModePercent}</option>
                <option value="stddev">{admin.trackingModeStddev}</option>
              </Select>
            </label>
            <label className="space-y-1">
              <span className="block font-medium">
                {admin.trackingToleranceValueLabel}
              </span>
              <input
                type="number"
                min="0"
                step="any"
                className={fieldClass}
                value={trackingValue}
                onChange={(e) => setTrackingValue(e.target.value)}
              />
            </label>
          </div>
          <ChartWindow
            nameSuffix="-deep-analysis"
            preset={windowPreset}
            rangeFrom={rangeFrom}
            rangeTo={rangeTo}
            bucket={chartBucket}
            monthCount={monthCount}
            copy={tt}
            onPreset={setWindowPreset}
            onBucket={setChartBucket}
            onMonthCount={setMonthCount}
            onRangeFrom={setRangeFrom}
            onRangeTo={setRangeTo}
          />
        </section>
      ) : null}

      <label className="flex min-h-10 items-center gap-2">
        <input
          type="checkbox"
          checked={forceRefresh}
          onChange={(e) => setForceRefresh(e.target.checked)}
        />
        <span>{copy.deepAnalysisForceRefresh}</span>
      </label>

      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-line/70 pt-4">
        {onCancel ? (
          <button
            type="button"
            className="min-h-10 border border-line px-3 font-medium text-ink"
            onClick={onCancel}
          >
            {t.common.close}
          </button>
        ) : null}
        <button
          type="submit"
          className="min-h-10 border border-teal/60 bg-teal-soft/40 px-3 font-medium text-teal-deep disabled:cursor-not-allowed disabled:opacity-50"
          disabled={loading || activeReports.length === 0}
          aria-busy={loading}
        >
          {loading
            ? copy.runningDeepFinancialAnalysis
            : copy.deepAnalysisConfirm}
        </button>
      </div>
    </form>
  );
}

/** Modal wrapper kept for any residual callers; the Insights tab uses ``DeepAnalysisForm``. */
export function DeepAnalysisDialog({
  open,
  onClose,
  ...formProps
}: DialogProps) {
  const t = useMessages();
  const copy = t.insights;
  return (
    <DetailDialog
      open={open}
      title={copy.deepAnalysisDialogTitle}
      onClose={onClose}
      closeLabel={t.common.close}
      wide
    >
      <DeepAnalysisForm {...formProps} onCancel={onClose} />
    </DetailDialog>
  );
}
