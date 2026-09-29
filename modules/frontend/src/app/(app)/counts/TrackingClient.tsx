"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { hasTenantAdmin } from "@/lib/acl";
import type {
  ConsumptionTracking,
  TrackedMetric,
  TrackingRow,
  TrackingStatus,
} from "@/lib/types";

import { ReceiveStockPanel } from "./ReceiveStockPanel";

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

const ROW_ACCENT: Record<TrackingStatus, string> = {
  above: "border-l-block",
  below: "border-l-warn",
  within: "border-l-transparent",
  insufficient_history: "border-l-transparent",
};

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

function worstStatus(row: TrackingRow, metrics: MetricKey[]): TrackingStatus {
  const statuses = metrics.map((key) => row[key].status);
  if (statuses.includes("above")) return "above";
  if (statuses.includes("below")) return "below";
  if (statuses.includes("within")) return "within";
  return "insufficient_history";
}

export default function TrackingClient() {
  const t = useMessages();
  const tt = t.tracking;
  const { auth, sites } = useSelectedBin();
  const searchParams = useSearchParams();
  const filterItemId = searchParams.get("item_id") ?? "";
  const [data, setData] = useState<ConsumptionTracking | null>(null);
  const [period, setPeriod] = useState<Period>("current");
  const [siteId, setSiteId] = useState("");
  const [metricFilter, setMetricFilter] = useState<MetricFilter>("all");
  const [alertsOnly, setAlertsOnly] = useState(searchParams.get("alerts") === "1");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    apiFetch<ConsumptionTracking>("consumption-tracking", {
      searchParams: {
        period,
        ...(siteId ? { site_id: siteId } : {}),
        ...(filterItemId ? { item_id: filterItemId } : {}),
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
  }, [period, siteId, filterItemId, refreshKey]);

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
            className={`inline-block border px-1.5 py-0.5 text-[11px] font-medium ${STATUS_BADGE[metric.status]}`}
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
        {metric.history.length > 0 ? (
          <p className="text-xs text-ink-muted tabular-nums">
            {tt.history}: {metric.history.map((point) => formatQty(point.quantity)).join(" · ")}
          </p>
        ) : null}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <header>
        <h2 className="text-3xl font-bold tracking-tight">{tt.title}</h2>
        <p className="text-ink-muted mt-1.5 leading-relaxed max-w-2xl">{tt.subtitle}</p>
        {windowSummary ? (
          <p className="mt-2 text-sm text-ink-muted">
            {windowSummary}
            {firstRow
              ? ` · ${tt.periodRange
                  .replace("{start}", firstRow.period_start)
                  .replace("{end}", firstRow.period_end)}`
              : null}
            {hasTenantAdmin(auth) ? (
              <>
                {" · "}
                <Link href="/admin" className="underline text-teal">
                  {tt.configure}
                </Link>
              </>
            ) : null}
          </p>
        ) : null}
        {filterItemId ? (
          <p className="mt-2 text-sm text-ink-muted">
            {tt.filteredByItem}{" "}
            <span className="text-ink">
              {firstRow ? `${firstRow.item_code} · ${firstRow.item_name}` : filterItemId.slice(0, 8)}
            </span>
            {" · "}
            <Link href="/counts" className="underline text-teal">
              {tt.clearItemFilter}
            </Link>
          </p>
        ) : null}
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      <ReceiveStockPanel
        siteId={siteId}
        onReceived={() => {
          setError(null);
          setRefreshKey((key) => key + 1);
        }}
        onError={setError}
      />

      <section className="vp-panel text-sm flex flex-wrap items-end gap-4">
        <label className="space-y-1">
          <span className="block font-medium">{tt.periodLabel}</span>
          <select
            className="border border-line px-2.5 py-2"
            value={period}
            onChange={(e) => setPeriod(e.target.value as Period)}
          >
            <option value="current">{tt.periodCurrent}</option>
            <option value="previous">{tt.periodPrevious}</option>
          </select>
        </label>
        <label className="space-y-1">
          <span className="block font-medium">{tt.siteLabel}</span>
          <select
            className="border border-line px-2.5 py-2"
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
        <label className="space-y-1">
          <span className="block font-medium">{tt.metricLabel}</span>
          <select
            className="border border-line px-2.5 py-2"
            value={metricFilter}
            onChange={(e) => setMetricFilter(e.target.value as MetricFilter)}
          >
            <option value="all">{tt.metricAll}</option>
            <option value="ordered">{tt.metricOrdered}</option>
            <option value="received">{tt.metricReceived}</option>
            <option value="consumed">{tt.metricConsumed}</option>
          </select>
        </label>
        <label className="flex items-center gap-2 py-2">
          <input
            type="checkbox"
            checked={alertsOnly}
            onChange={(e) => setAlertsOnly(e.target.checked)}
          />
          <span className="font-medium">{tt.alertsOnly}</span>
        </label>
        <div className="flex gap-2 ml-auto">
          <span className={`border px-2 py-1 text-xs font-medium ${STATUS_BADGE.above}`}>
            {tt.alertsAbove.replace("{count}", String(alertTotals.above))}
          </span>
          <span className={`border px-2 py-1 text-xs font-medium ${STATUS_BADGE.below}`}>
            {tt.alertsBelow.replace("{count}", String(alertTotals.below))}
          </span>
        </div>
      </section>

      {period === "current" ? <p className="vp-callout-warn text-sm">{tt.inProgressHint}</p> : null}

      {loading && !data ? (
        <p className="text-ink-muted">Loading…</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-ink-muted">
          {(data?.items.length ?? 0) === 0 ? tt.empty : tt.emptyFiltered}
        </p>
      ) : (
        <div className="vp-panel p-0 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-surface-sunken text-left">
              <tr>
                <th className="px-3 py-2 font-medium">{tt.colProduct}</th>
                <th className="px-3 py-2 font-medium">{tt.colSite}</th>
                {metrics.map((key) => (
                  <th key={key} className="px-3 py-2 font-medium">
                    {columnLabel[key]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((row) => (
                <tr
                  key={`${row.item_id}-${row.site_id}`}
                  className={`align-top border-l-4 ${ROW_ACCENT[worstStatus(row, metrics)]}`}
                >
                  <td className="px-3 py-2">
                    <Link href={`/catalog/items/${row.item_id}`} className="underline text-teal">
                      {row.item_code}
                    </Link>
                    <span className="block text-xs text-ink-muted">{row.item_name}</span>
                  </td>
                  <td className="px-3 py-2">
                    {row.site_code}
                    <span className="block text-xs text-ink-muted">{row.site_name}</span>
                  </td>
                  {metrics.map((key) => (
                    <td key={key} className="px-3 py-2">
                      {renderMetric(row[key], row.quantity_uom)}
                      {key === "received" ? (
                        <p className="text-xs text-ink-muted tabular-nums mt-1">
                          {tt.fromSuppliers} {formatQty(row.received_from_suppliers)} · {tt.fromTransfers}{" "}
                          {formatQty(row.received_from_transfers)}
                        </p>
                      ) : null}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
