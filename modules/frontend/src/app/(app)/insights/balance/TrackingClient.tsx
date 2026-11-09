"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { TablePagination, usePagedList } from "@/components/table-prefs";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { hasTenantAdmin } from "@/lib/acl";
import type {
  ChartUnit,
  ConsumptionTracking,
  InventoryItem,
  TrackedMetric,
  TrackingStatus,
} from "@/lib/types";

import { BalanceChart } from "./BalanceChart";
import { ChartWindow, type SpanCount, type WindowPreset } from "./ChartWindow";

type Period = "current" | "previous";
type MetricKey = "ordered" | "received" | "consumed";
type MetricFilter = "all" | MetricKey;

const ALL_METRICS: MetricKey[] = ["ordered", "received", "consumed"];

const STATUS_BADGE: Record<TrackingStatus, string> = {
  above: "bg-block-soft text-block border-block",
  below: "bg-warn-soft text-warn border-warn",
  within: "bg-ok-soft text-ok border-ok",
  insufficient_history: "bg-surface-sunken text-ink-muted border-line",
};

const CHIP_IDLE = "bg-surface-sunken/80 text-ink-muted border-line";

function isAlert(status: TrackingStatus): boolean {
  return status === "above" || status === "below";
}

function formatQty(value: string | null): string {
  if (value == null) return "—";
  const n = Number(value);
  return Number.isFinite(n) ? n.toLocaleString(undefined, { maximumFractionDigits: 2 }) : value;
}

function visibleMetrics(filter: MetricFilter): MetricKey[] {
  return filter === "all" ? ALL_METRICS : [filter];
}

function chartSearchParams(
  preset: WindowPreset,
  rangeFrom: string,
  rangeTo: string,
  bucket: ChartUnit | "",
): Record<string, string> {
  if (preset === "range") {
    if (!rangeFrom || !rangeTo || rangeFrom > rangeTo) return {};
    return {
      chart_from: rangeFrom,
      chart_to: rangeTo,
      ...(bucket ? { chart_bucket: bucket } : {}),
    };
  }
  if (!preset) return {};
  const [count, unit] = preset.split("-");
  const params: Record<string, string> = { chart_count: count, chart_unit: unit };
  if (bucket && bucket !== unit) params.chart_bucket = bucket;
  return params;
}

type Props = {
  /** When true, render as a dashboard section (no page-level hero title). */
  embedded?: boolean;
  /** When true, the page already has a module title above this report. */
  framed?: boolean;
};

export default function TrackingClient({ embedded = false, framed = false }: Props) {
  const t = useMessages();
  const tt = t.tracking;
  const tablePaginationLabels = t.tablePagination;
  const { auth, sites } = useSelectedBin();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const filterItemId = searchParams.get("item_id") ?? "";
  const [data, setData] = useState<ConsumptionTracking | null>(null);
  const [catalog, setCatalog] = useState<InventoryItem[]>([]);
  const [period, setPeriod] = useState<Period>(searchParams.get("period") === "previous" ? "previous" : "current");
  const [siteId, setSiteId] = useState(searchParams.get("site_id") ?? "");
  const [metricFilter, setMetricFilter] = useState<MetricFilter>("all");
  const [alertsOnly, setAlertsOnly] = useState(searchParams.get("alerts") === "1");
  const [windowPreset, setWindowPreset] = useState<WindowPreset>("");
  const [windowLength, setWindowLength] = useState<SpanCount>("3");
  const [chartBucket, setChartBucket] = useState<ChartUnit | "">("");
  const [rangeFrom, setRangeFrom] = useState("");
  const [rangeTo, setRangeTo] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);

  useEffect(() => {
    void apiFetch<{ items: InventoryItem[] }>("items", { searchParams: { limit: "200" } })
      .then((list) => setCatalog(list.items ?? []))
      .catch(() => setCatalog([]));
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const chartParams = chartSearchParams(windowPreset, rangeFrom, rangeTo, chartBucket);
    apiFetch<ConsumptionTracking>("consumption-tracking", {
      searchParams: {
        period,
        ...(siteId ? { site_id: siteId } : {}),
        ...(filterItemId ? { item_id: filterItemId } : {}),
        ...chartParams,
      },
    })
      .then((next) => {
        if (cancelled) return;
        setData(next);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(formatApiError(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [period, siteId, filterItemId, windowPreset, rangeFrom, rangeTo, chartBucket]);

  function setItemFilter(itemId: string) {
    const params = new URLSearchParams(searchParams.toString());
    if (itemId) params.set("item_id", itemId);
    else params.delete("item_id");
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname);
  }

  const metrics = useMemo(() => visibleMetrics(metricFilter), [metricFilter]);
  const columnLabel: Record<MetricKey, string> = {
    ordered: tt.colOrdered,
    received: tt.colReceived,
    consumed: tt.colConsumed,
  };
  const statusLabel: Record<TrackingStatus, string> = {
    above: tt.statusAbove,
    below: tt.statusBelow,
    within: tt.statusWithin,
    insufficient_history: tt.statusInsufficient,
  };

  const rows = useMemo(() => {
    const all = data?.items ?? [];
    if (!alertsOnly) return all;
    return all.filter((row) => metrics.some((key) => isAlert(row[key].status)));
  }, [data, alertsOnly, metrics]);

  const tablePaging = usePagedList(rows);

  const chartRow = useMemo(() => {
    if (rows.length === 0) return null;
    return rows.find((row) => `${row.item_id}-${row.site_id}` === selectedKey) ?? rows[0];
  }, [rows, selectedKey]);

  const alertTotals = useMemo(() => {
    let above = 0;
    let below = 0;
    for (const row of data?.items ?? []) {
      for (const key of metrics) {
        if (row[key].status === "above") above += 1;
        if (row[key].status === "below") below += 1;
      }
    }
    return { above, below };
  }, [data, metrics]);

  const windowSummary = data
    ? tt.windowSummary
        .replace("{lookback}", String(data.lookback_periods))
        .replace(
          "{granularity}",
          data.granularity === "week" ? tt.granularityWeek : tt.granularityMonth,
        )
        .replace(
          "{tolerance}",
          data.tolerance_mode === "percent"
            ? `±${formatQty(data.tolerance_value)}%`
            : `±${formatQty(data.tolerance_value)}σ`,
        )
    : null;
  const firstRow = data?.items[0];

  function renderMetric(metric: TrackedMetric, uom: string) {
    return (
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold tabular-nums">
            {formatQty(metric.current)} <span className="text-ink-muted font-normal">{uom}</span>
          </span>
          <span
            className={`inline-block border rounded-sm px-1.5 py-0.5 text-[11px] font-medium ${STATUS_BADGE[metric.status]}`}
          >
            {statusLabel[metric.status]}
          </span>
        </div>
        {metric.baseline != null ? (
          <p className="text-xs text-ink-muted tabular-nums">
            {tt.baseline} {formatQty(metric.baseline)} · {tt.band} {formatQty(metric.lower)}–
            {formatQty(metric.upper)}
          </p>
        ) : null}
      </div>
    );
  }

  const TitleTag = embedded || framed ? "h3" : "h2";
  const selectClass = "vp-input w-full min-h-10 px-2.5 py-2 text-base sm:text-sm";
  const alertChips = (
    <div className="flex flex-wrap gap-2" aria-live="polite">
      <span
        className={`inline-flex items-center border rounded-sm px-2 py-1 text-xs font-medium tabular-nums ${
          alertTotals.above > 0 ? STATUS_BADGE.above : CHIP_IDLE
        }`}
      >
        {tt.alertsAbove.replace("{count}", String(alertTotals.above))}
      </span>
      <span
        className={`inline-flex items-center border rounded-sm px-2 py-1 text-xs font-medium tabular-nums ${
          alertTotals.below > 0 ? STATUS_BADGE.below : CHIP_IDLE
        }`}
      >
        {tt.alertsBelow.replace("{count}", String(alertTotals.below))}
      </span>
    </div>
  );

  return (
    <div className={embedded ? "space-y-4" : "space-y-6"}>
      <header className={embedded ? "space-y-2" : "space-y-2"}>
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-start sm:justify-between">
          <div className="min-w-0 max-w-2xl">
            <TitleTag
              id={embedded ? "home-balance-heading" : undefined}
              className={
                embedded || framed
                  ? "text-xl font-semibold tracking-tight text-ink"
                  : "text-3xl font-bold tracking-tight text-ink"
              }
            >
              {tt.title}
            </TitleTag>
            {!embedded ? (
              <p className="text-ink-muted mt-1.5 leading-relaxed text-pretty">{tt.subtitle}</p>
            ) : (
              <p className="text-ink-muted mt-1 text-sm leading-relaxed text-pretty">
                {tt.dashboardBlurb}
              </p>
            )}
          </div>
          {embedded ? <div className="shrink-0">{alertChips}</div> : null}
        </div>
        {windowSummary ? (
          <p className="text-sm text-ink-muted text-pretty">
            {windowSummary}
            {firstRow
              ? ` · ${tt.periodRange
                  .replace("{start}", firstRow.period_start)
                  .replace("{end}", firstRow.period_end)}`
              : null}
            {hasTenantAdmin(auth) ? (
              <>
                {" · "}
                <Link
                  href="/admin"
                  className="underline underline-offset-2 text-teal hover:text-teal-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
                >
                  {tt.configure}
                </Link>
              </>
            ) : null}
          </p>
        ) : null}
        {data?.notes?.includes("consumption_follows_receipts") ? (
          <p className="text-sm text-ink text-pretty">{tt.consumedFollowsReceipts}</p>
        ) : null}
        {filterItemId ? (
          <p className="text-sm text-ink-muted">
            {tt.filteredByItem}{" "}
            <span className="text-ink">
              {firstRow
                ? `${firstRow.item_code} · ${firstRow.item_name}`
                : catalog.find((item) => item.id === filterItemId)?.code ?? filterItemId.slice(0, 8)}
            </span>
            {" · "}
            <button
              type="button"
              className="underline underline-offset-2 text-teal hover:text-teal-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
              onClick={() => setItemFilter("")}
            >
              {tt.clearItemFilter}
            </button>
          </p>
        ) : null}
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      <section className="text-sm space-y-3 border-b border-line/70 pb-4" aria-label={tt.filtersAria}>
        <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
          <label className="space-y-1 min-w-[9.5rem] flex-1 sm:flex-none">
            <span className="block font-medium">{tt.periodLabel}</span>
            <select
              className={selectClass}
              value={period}
              onChange={(e) => setPeriod(e.target.value as Period)}
            >
              <option value="current">{tt.periodCurrent}</option>
              <option value="previous">{tt.periodPrevious}</option>
            </select>
          </label>
          <label className="space-y-1 min-w-[9.5rem] flex-1 sm:flex-none">
            <span className="block font-medium">{tt.siteLabel}</span>
            <select
              className={selectClass}
              value={siteId}
              onChange={(e) => setSiteId(e.target.value)}
            >
              <option value="">{tt.allSites}</option>
              {sites.map((site) => (
                <option key={site.id} value={site.id}>
                  {site.code} · {site.name}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1 min-w-[12rem] flex-1 sm:flex-none sm:max-w-[16rem]">
            <span className="block font-medium">{tt.itemLabel}</span>
            <select
              className={selectClass}
              value={filterItemId}
              onChange={(e) => setItemFilter(e.target.value)}
            >
              <option value="">{tt.allItems}</option>
              {catalog.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code} · {item.name}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1 min-w-[9.5rem] flex-1 sm:flex-none">
            <span className="block font-medium">{tt.metricLabel}</span>
            <select
              className={selectClass}
              value={metricFilter}
              onChange={(e) => setMetricFilter(e.target.value as MetricFilter)}
            >
              <option value="all">{tt.metricAll}</option>
              <option value="ordered">{tt.metricOrdered}</option>
              <option value="received">{tt.metricReceived}</option>
              <option value="consumed">{tt.metricConsumed}</option>
            </select>
          </label>
          <label className="inline-flex items-center gap-2 min-h-11 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={alertsOnly}
              onChange={(e) => setAlertsOnly(e.target.checked)}
              className="h-5 w-5 accent-[var(--teal)]"
            />
            <span className="font-medium">{tt.alertsOnly}</span>
          </label>
          {!embedded ? <div className="ml-auto">{alertChips}</div> : null}
        </div>
        <ChartWindow
          preset={windowPreset}
          rangeFrom={rangeFrom}
          rangeTo={rangeTo}
          bucket={chartBucket}
          copy={tt}
          length={windowLength}
          onLength={setWindowLength}
          onPreset={setWindowPreset}
          onBucket={setChartBucket}
          onRangeFrom={setRangeFrom}
          onRangeTo={setRangeTo}
        />
      </section>

      {period === "current" ? (
        <p className="vp-inline-warn text-sm leading-relaxed text-pretty py-1">{tt.inProgressHint}</p>
      ) : null}

      <section className="space-y-2" aria-label={tt.chartSectionAria}>
        {chartRow && data ? (
          <BalanceChart
            row={chartRow}
            metrics={metrics}
            granularity={data.chart_unit ?? data.granularity}
            lookback={data.lookback_periods}
            labels={columnLabel}
            copy={tt}
          />
        ) : null}
        {rows.length > 1 ? <p className="text-sm text-ink-muted">{tt.chartPick}</p> : null}
      </section>

      <section className="space-y-2" aria-label={tt.tableSectionAria}>
        {embedded && rows.length > 0 ? (
          <h4 className="text-sm font-semibold tracking-tight text-ink">{tt.tableSectionTitle}</h4>
        ) : null}
        {loading && !data ? (
          <p className="text-sm text-ink-muted" role="status">
            {t.home.balanceLoading}
          </p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-ink-muted text-pretty py-2" role="status">
            {(data?.items.length ?? 0) === 0 ? tt.empty : tt.emptyFiltered}
          </p>
        ) : (
          <div className="overflow-x-auto border border-line/70 rounded-sm">
            <table className="w-full text-sm">
              <thead className="bg-surface-sunken text-left">
                <tr>
                  <th className="px-3 py-2.5 font-medium">{tt.colProduct}</th>
                  <th className="px-3 py-2.5 font-medium">{tt.colSite}</th>
                  {metrics.map((key) => (
                    <th key={key} className="px-3 py-2.5 font-medium">
                      {columnLabel[key]}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {tablePaging.pageRows.map((row) => {
                  const selected =
                    chartRow != null &&
                    chartRow.item_id === row.item_id &&
                    chartRow.site_id === row.site_id;
                  return (
                    <tr
                      key={`${row.item_id}-${row.site_id}`}
                      tabIndex={0}
                      aria-selected={selected}
                      onClick={() => setSelectedKey(`${row.item_id}-${row.site_id}`)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          setSelectedKey(`${row.item_id}-${row.site_id}`);
                        }
                      }}
                      className={`align-top cursor-pointer transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-teal ${
                        selected
                          ? "bg-teal-soft/70"
                          : "hover:bg-teal-soft/40 active:bg-teal-soft/55"
                      }`}
                    >
                      <td className="px-3 py-2.5">
                        <Link
                          href={`/catalog/items/${row.item_id}`}
                          className="underline underline-offset-2 text-teal hover:text-teal-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
                          onClick={(event) => event.stopPropagation()}
                        >
                          {row.item_code}
                        </Link>
                        <span className="block text-xs text-ink-muted break-words">
                          {row.item_name}
                        </span>
                      </td>
                      <td className="px-3 py-2.5">
                        {row.site_code}
                        <span className="block text-xs text-ink-muted break-words">
                          {row.site_name}
                        </span>
                      </td>
                      {metrics.map((key) => (
                        <td key={key} className="px-3 py-2.5">
                          {renderMetric(row[key], row.quantity_uom)}
                          {key === "received" ? (
                            <p className="text-xs text-ink-muted tabular-nums mt-1">
                              {tt.fromSuppliers} {formatQty(row.received_from_suppliers)} ·{" "}
                              {tt.fromTransfers} {formatQty(row.received_from_transfers)}
                            </p>
                          ) : null}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <div className="px-3 pb-3 pt-1">
              <TablePagination
                labels={tablePaginationLabels}
                pageIndex={tablePaging.pageIndex}
                pageCount={tablePaging.pageCount}
                total={tablePaging.total}
                pageSize={tablePaging.pageSize}
                onPageChange={tablePaging.setPageIndex}
              />
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
