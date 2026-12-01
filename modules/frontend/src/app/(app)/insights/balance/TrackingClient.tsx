"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore, type FormEvent } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import {
  TablePagination,
  TablePrefsControl,
  TableSortHeader,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch, formatApiError } from "@/lib/api";
import { balanceCapabilities, type BalanceTableMetric } from "@/lib/balanceCapabilities";
import { getInventoryItems } from "@/lib/referenceData";
import type {
  BandRules,
  ChartUnit,
  ConsumptionTracking,
  InventoryItem,
  TrackedMetric,
  TrackingGranularity,
  TrackingRow,
  TrackingStatus,
  TrackingToleranceMode,
} from "@/lib/types";

import { BoughtAheadReport, type BoughtAheadFocus } from "../BoughtAheadReport";
import {
  isPrintingDashboard,
  publishLiveDashboardConfig,
  readDashboardConfig,
  writeDashboardConfig,
  subscribePrintingDashboard,
  type DashboardConfig,
} from "../dashboardConfig";
import { BalanceChart, type BalanceFocusPeriod } from "./BalanceChart";
import {
  allowedBuckets,
  ChartWindow,
  type MonthSpan,
  type WindowPreset,
} from "./ChartWindow";
import { periodStartIso, PurchaseChart, shiftPeriodIso, type PurchaseLine } from "./PurchaseChart";

type Period = "current" | "previous";
type MetricKey = BalanceTableMetric;
type BalanceMetricKey = "ordered" | "received" | "consumed";
type MetricFilter = "all" | MetricKey;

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

function statusFromBand(
  value: number,
  band: { baseline: string | null; lower: string | null; upper: string | null } | undefined,
): TrackingStatus {
  if (!band) return "insufficient_history";
  const upper = band.upper != null && band.upper !== "" ? Number(band.upper) : null;
  const lower = band.lower != null && band.lower !== "" ? Number(band.lower) : null;
  if (upper != null && Number.isFinite(upper) && value > upper) return "above";
  if (lower != null && Number.isFinite(lower) && value < lower) return "below";
  if (band.baseline != null && band.baseline !== "") return "within";
  return "insufficient_history";
}

/** Build a display metric from a historical chart sample for the focused period. */
function metricAtPeriod(
  row: TrackingRow,
  key: BalanceMetricKey | "consumption_purchase_ratio",
  periodStart: string,
): TrackedMetric | null {
  const point = row.chart.find((sample) => sample.period_start === periodStart);
  if (!point) return null;
  const raw =
    key === "ordered"
      ? point.ordered
      : key === "received"
        ? point.received
        : key === "consumed"
          ? point.consumed
          : point.consumption_purchase_ratio;
  if (raw == null || raw === "") return null;
  const band =
    key === "ordered"
      ? point.ordered_band
      : key === "received"
        ? point.received_band
        : key === "consumed"
          ? point.consumed_band
          : point.consumption_purchase_ratio_band;
  const value = Number(raw) || 0;
  return {
    current: raw,
    baseline: band?.baseline ?? null,
    lower: band?.lower ?? null,
    upper: band?.upper ?? null,
    status: statusFromBand(value, band),
    history: [],
  };
}

function periodContainsDay(periodStart: string, day: string, nextStart: string | null): boolean {
  if (nextStart) return day >= periodStart && day < nextStart;
  return day >= periodStart;
}

/** Narrowest band-setting level for “set for …” on alerts (item → class → site → org). */
function bandProvenance(
  row: TrackingRow,
  copy: {
    bandProvenanceSite: string;
    bandProvenanceClass: string;
    bandProvenanceItem: string;
    bandProvenanceOrg: string;
  },
): string | null {
  const band: BandRules | undefined = row.band;
  if (!band?.levels || Object.keys(band.levels).length === 0) return null;
  const levels = Object.values(band.levels);
  if (levels.includes("item")) {
    return copy.bandProvenanceItem.replace("{subject}", row.item_code);
  }
  if (levels.includes("item_class")) {
    const subject = row.item_class?.replaceAll("_", " ") ?? "category";
    return copy.bandProvenanceClass.replace("{subject}", subject);
  }
  if (levels.includes("site")) {
    return copy.bandProvenanceSite.replace("{subject}", row.site_code);
  }
  return copy.bandProvenanceOrg;
}

function visibleMetrics(filter: MetricFilter, available: readonly MetricKey[]): MetricKey[] {
  if (filter === "all") return [...available];
  return available.includes(filter) ? [filter] : [...available];
}

function siteLocalIsoDate(iso: string | null, timeZone?: string): string | null {
  if (!iso) return null;
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso.slice(0, 10) || null;
  if (timeZone) {
    try {
      const parts = new Intl.DateTimeFormat("en-CA", {
        timeZone,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      }).formatToParts(parsed);
      const year = parts.find((p) => p.type === "year")?.value;
      const month = parts.find((p) => p.type === "month")?.value;
      const day = parts.find((p) => p.type === "day")?.value;
      if (year && month && day) return `${year}-${month}-${day}`;
    } catch {
      // Unrecognized IANA timezone falls back to UTC date prefix.
    }
  }
  return parsed.toISOString().slice(0, 10);
}

function localToday(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

function monthSpanStart(today: string, count: number): string {
  const current = periodStartIso(today, "month");
  return shiftPeriodIso(current, "month", -(Math.max(1, count) - 1));
}

function spanDaysBetween(from: string, to: string): number {
  const start = Date.parse(`${from}T00:00:00Z`);
  const end = Date.parse(`${to}T00:00:00Z`);
  if (!Number.isFinite(start) || !Number.isFinite(end) || end < start) return 0;
  return Math.round((end - start) / 86_400_000);
}

/** Full history start for Months → All; provisional 24 months until purchases load. */
function allHistoryFrom(earliestPurchase: string | null, today: string): string {
  if (earliestPurchase && earliestPurchase < today) return earliestPurchase;
  return monthSpanStart(today, 24);
}

/** Months → All prefers weekly buckets so Balance history stays readable. */
function resolveAllMonthBucket(bucket: ChartUnit | "", spanDays: number): ChartUnit {
  const allowed = allowedBuckets({ windowUnit: "month", spanDays: Math.max(spanDays, 31) });
  if (bucket && allowed.includes(bucket)) return bucket;
  if (allowed.includes("week")) return "week";
  return allowed[allowed.length - 1] ?? "month";
}

function purchaseView(
  preset: WindowPreset,
  bucket: ChartUnit | "",
  rangeFrom: string,
  rangeTo: string,
  earliestPurchase: string | null,
  alertGrain: "week" | "month",
  lookback: number,
  monthCount: MonthSpan,
): { bucket: ChartUnit; range: { from: string; to: string } } {
  const today = localToday();
  const rank: Record<ChartUnit, number> = { day: 0, week: 1, month: 2 };
  if (preset === "range") {
    if (!rangeFrom || !rangeTo || rangeFrom > rangeTo) {
      return { bucket: bucket || "day", range: { from: "9999-12-31", to: "0001-01-01" } };
    }
    const chosen =
      bucket === "week" || bucket === "month" || bucket === "day" ? bucket : "day";
    return { bucket: chosen, range: { from: rangeFrom, to: rangeTo } };
  }
  if (preset === "") {
    const current = periodStartIso(today, alertGrain);
    const periods = Math.max(1, lookback);
    return {
      bucket: alertGrain,
      range: { from: shiftPeriodIso(current, alertGrain, -periods), to: today },
    };
  }
  if (preset === "month" && !monthCount) {
    const from = allHistoryFrom(earliestPurchase, today);
    return {
      bucket: resolveAllMonthBucket(bucket, spanDaysBetween(from, today)),
      range: { from, to: today },
    };
  }
  if (preset === "month" && monthCount) {
    const chosen = bucket && rank[bucket] <= rank.month ? bucket : "month";
    return { bucket: chosen, range: { from: monthSpanStart(today, Number(monthCount)), to: today } };
  }
  // day / week presets: full purchase history, bucket at or finer than the preset
  const chosen = bucket && rank[bucket] <= rank[preset] ? bucket : preset;
  return {
    bucket: chosen,
    range: {
      from: earliestPurchase && earliestPurchase < today ? earliestPurchase : allHistoryFrom(null, today),
      to: today,
    },
  };
}

function chartSearchParams(
  preset: WindowPreset,
  rangeFrom: string,
  rangeTo: string,
  bucket: ChartUnit | "",
  earliestPurchase: string | null,
  alertGrain: "week" | "month",
  lookback: number,
  monthCount: MonthSpan,
): Record<string, string> {
  const view = purchaseView(
    preset,
    bucket,
    rangeFrom,
    rangeTo,
    earliestPurchase,
    alertGrain,
    lookback,
    monthCount,
  );
  // Alert mode still needs a chart span: without chart_from/to the API leaves
  // row.chart empty and Balance history falls back to lookback history with no bands.
  if (preset === "range" && (!rangeFrom || !rangeTo || rangeFrom > rangeTo)) return {};
  return {
    chart_from: view.range.from,
    chart_to: view.range.to,
    chart_bucket: view.bucket,
  };
}

type PoListItem = {
  id: string;
  invoice_date: string | null;
  confirmed_at: string | null;
  destination_site_id: string;
  cancelled_at: string | null;
  lines?: {
    item_id: string;
    cancelled_at: string | null;
    qty_ordered: string;
    qty_uom: string;
    unit_cost: string;
    currency: string;
  }[] | null;
};

type PurchaseDay = PurchaseLine;

/** The dashboard configuration a printed copy should reproduce. */
export type ChartArchive = DashboardConfig;

type Props = {
  /** When true, render as a dashboard section (no page-level hero title). */
  embedded?: boolean;
  /** When true, the page already has a module title above this report. */
  framed?: boolean;
  /** Printed copy: reproduce the configuration the user has open, and list every row. */
  archive?: ChartArchive | null;
  unpaged?: boolean;
};

export default function TrackingClient({ embedded = false, framed = false, archive = null, unpaged: unpagedProp = false }: Props) {
  const printing = useSyncExternalStore(subscribePrintingDashboard, isPrintingDashboard, () => false);
  const unpaged = unpagedProp || printing;
  const t = useMessages();
  const tt = t.tracking;
  const tablePaginationLabels = t.tablePagination;
  const { auth, sites, settings } = useSelectedBin();
  const caps = useMemo(() => balanceCapabilities(settings), [settings]);
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const landingParams = useRef(searchParams);
  const hydratedUser = useRef<string | null>(null);
  const filterItemId = archive ? archive.itemId : (searchParams.get("item_id") ?? "");
  const [data, setData] = useState<ConsumptionTracking | null>(null);
  const [catalog, setCatalog] = useState<InventoryItem[]>([]);
  const [period, setPeriod] = useState<Period>(
    archive?.period ?? (searchParams.get("period") === "previous" ? "previous" : "current"),
  );
  const [siteId, setSiteId] = useState(archive?.siteId ?? searchParams.get("site_id") ?? "");
  const [metricFilter, setMetricFilter] = useState<MetricFilter>(archive?.metricFilter ?? "all");
  const [alertsOnly, setAlertsOnly] = useState(archive?.alertsOnly ?? searchParams.get("alerts") === "1");
  const [windowPreset, setWindowPreset] = useState<WindowPreset>(archive?.windowPreset ?? "month");
  const [monthCount, setMonthCount] = useState<MonthSpan>(archive?.monthCount ?? "");
  /** Months → All defaults to weekly series for Balance history. */
  const [chartBucket, setChartBucket] = useState<ChartUnit | "">(archive?.chartBucket ?? "week");
  const [rangeFrom, setRangeFrom] = useState(archive?.rangeFrom ?? "");
  const [rangeTo, setRangeTo] = useState(archive?.rangeTo ?? "");
  const [purchasesReady, setPurchasesReady] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [fitToken, setFitToken] = useState(0);
  const [balanceZoom, setBalanceZoom] = useState(1);
  const [confirmedOrders, setConfirmedOrders] = useState<PoListItem[]>([]);
  const [windowSaved, setWindowSaved] = useState<string | null>(null);
  const [trackingGranularity, setTrackingGranularity] = useState<TrackingGranularity>(
    archive?.trackingGranularity ?? settings.tracking_granularity,
  );
  const [trackingLookback, setTrackingLookback] = useState(
    archive?.trackingLookback ?? String(settings.tracking_lookback_periods),
  );
  const [trackingMode, setTrackingMode] = useState<TrackingToleranceMode>(
    archive?.trackingMode ?? settings.tracking_tolerance_mode,
  );
  const [trackingValue, setTrackingValue] = useState(
    archive?.trackingValue ?? settings.tracking_tolerance_value,
  );

  const siteTimezoneById = useMemo(() => {
    const map = new Map<string, string>();
    for (const site of sites) map.set(site.id, site.timezone);
    return map;
  }, [sites]);

  const purchaseDays = useMemo<PurchaseDay[]>(() => {
    const marks: PurchaseDay[] = [];
    for (const order of confirmedOrders) {
      if (!order.confirmed_at || order.cancelled_at) continue;
      const day =
        order.invoice_date ||
        siteLocalIsoDate(order.confirmed_at, siteTimezoneById.get(order.destination_site_id));
      if (!day) continue;
      for (const line of order.lines ?? []) {
        if (line.cancelled_at) continue;
        marks.push({
          itemId: line.item_id,
          siteId: order.destination_site_id,
          day,
          qty: Number(line.qty_ordered) || 0,
          uom: line.qty_uom,
          unitCost: Number(line.unit_cost) || 0,
          currency: line.currency,
        });
      }
    }
    return marks;
  }, [confirmedOrders, siteTimezoneById]);

  useEffect(() => {
    void getInventoryItems()
      .then((list) => setCatalog(list))
      .catch(() => setCatalog([]));
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const earliestPurchase = purchaseDays.reduce<string | null>((earliest, mark) => {
      if (siteId && mark.siteId !== siteId) return earliest;
      if (filterItemId && mark.itemId !== filterItemId) return earliest;
      return earliest == null || mark.day < earliest ? mark.day : earliest;
    }, null);
    const chartParams = chartSearchParams(
      windowPreset,
      rangeFrom,
      rangeTo,
      chartBucket,
      earliestPurchase,
      trackingGranularity === "week" ? "week" : "month",
      Number(trackingLookback) || 3,
      monthCount,
    );
    apiFetch<ConsumptionTracking>("consumption-tracking", {
      searchParams: {
        period,
        limit: "1000",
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
  }, [
    period,
    siteId,
    filterItemId,
    windowPreset,
    rangeFrom,
    rangeTo,
    chartBucket,
    purchaseDays,
    monthCount,
    trackingGranularity,
    trackingLookback,
  ]);

  useEffect(() => {
    if (archive) return;
    const saved = readDashboardConfig(auth?.user_id);
    if (saved) return;
    setTrackingGranularity(settings.tracking_granularity);
    setTrackingLookback(String(settings.tracking_lookback_periods));
    setTrackingMode(settings.tracking_tolerance_mode);
    setTrackingValue(settings.tracking_tolerance_value);
  }, [
    archive,
    auth?.user_id,
    settings.tracking_granularity,
    settings.tracking_lookback_periods,
    settings.tracking_tolerance_mode,
    settings.tracking_tolerance_value,
  ]);

  useEffect(() => {
    if (archive || !auth?.user_id || hydratedUser.current === auth.user_id) return;
    hydratedUser.current = auth.user_id;
    const saved = readDashboardConfig(auth.user_id);
    if (!saved) return;
    const params = landingParams.current;
    setTrackingGranularity(saved.trackingGranularity);
    setTrackingLookback(saved.trackingLookback);
    setTrackingMode(saved.trackingMode);
    setTrackingValue(saved.trackingValue);
    setWindowPreset(saved.windowPreset);
    setMonthCount(saved.monthCount);
    setChartBucket(saved.chartBucket);
    setRangeFrom(saved.rangeFrom);
    setRangeTo(saved.rangeTo);
    setMetricFilter(saved.metricFilter);
    if (!params.get("period")) setPeriod(saved.period);
    if (!params.get("site_id")) setSiteId(saved.siteId);
    if (params.get("alerts") == null) setAlertsOnly(saved.alertsOnly);
    if (!params.get("item_id") && saved.itemId) {
      const next = new URLSearchParams(params.toString());
      next.set("item_id", saved.itemId);
      const qs = next.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname);
    }
  }, [archive, auth?.user_id, pathname, router]);

  useEffect(() => {
    if (archive) return;
    publishLiveDashboardConfig({
      trackingGranularity,
      trackingLookback,
      trackingMode,
      trackingValue,
      windowPreset,
      monthCount,
      chartBucket,
      rangeFrom,
      rangeTo,
      period,
      siteId,
      itemId: filterItemId,
      metricFilter,
      alertsOnly,
    });
  }, [
    alertsOnly,
    archive,
    chartBucket,
    filterItemId,
    metricFilter,
    monthCount,
    period,
    rangeFrom,
    rangeTo,
    siteId,
    trackingGranularity,
    trackingLookback,
    trackingMode,
    trackingValue,
    windowPreset,
  ]);

  useEffect(() => {
    if (archive) return;
    return () => publishLiveDashboardConfig(null);
  }, [archive]);

  useEffect(() => {
    let cancelled = false;
    apiFetch<{ items: PoListItem[]; next_cursor?: string | null }>(
      "procurement/purchase-orders",
      { searchParams: { limit: "200", include_lines: "true" } },
    )
      .then(async (first) => {
        const orders = [...(first.items ?? [])];
        let cursor = first.next_cursor ?? "";
        while (cursor) {
          const page = await apiFetch<{ items: PoListItem[]; next_cursor?: string | null }>(
            "procurement/purchase-orders",
            { searchParams: { limit: "200", cursor, include_lines: "true" } },
          );
          orders.push(...(page.items ?? []));
          cursor = page.next_cursor ?? "";
        }
        if (cancelled) return;
        setConfirmedOrders(orders);
      })
      .catch(() => {
        if (!cancelled) setConfirmedOrders([]);
      })
      .finally(() => {
        if (!cancelled) setPurchasesReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  function saveDashboard(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!auth?.user_id) return;
    const lookback = Math.min(24, Math.max(1, Math.trunc(Number(trackingLookback) || 3)));
    const value = trackingValue.trim() || "0";
    setTrackingLookback(String(lookback));
    setTrackingValue(value);
    writeDashboardConfig(auth.user_id, {
      trackingGranularity,
      trackingLookback: String(lookback),
      trackingMode,
      trackingValue: value,
      windowPreset,
      monthCount,
      chartBucket,
      rangeFrom,
      rangeTo,
      period,
      siteId,
      itemId: filterItemId,
      metricFilter,
      alertsOnly,
    });
    setWindowSaved(tt.dashboardSaved);
  }

  function setItemFilter(itemId: string) {
    const params = new URLSearchParams(searchParams.toString());
    if (itemId) params.set("item_id", itemId);
    else params.delete("item_id");
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname);
  }

  useEffect(() => {
    if (metricFilter === "all") return;
    if (!caps.tableMetrics.includes(metricFilter)) setMetricFilter("all");
  }, [caps.tableMetrics, metricFilter]);

  const metrics = useMemo(
    () => visibleMetrics(metricFilter, caps.tableMetrics),
    [metricFilter, caps.tableMetrics],
  );
  const columnLabel = useMemo<Record<MetricKey, string>>(
    () => ({
      ordered: tt.colOrdered,
      received: tt.colReceived,
      consumed: tt.colConsumed,
      consumption_purchase_ratio: tt.colRatio,
    }),
    [tt.colConsumed, tt.colOrdered, tt.colRatio, tt.colReceived],
  );
  const statusLabel: Record<TrackingStatus, string> = {
    above: tt.statusAbove,
    below: tt.statusBelow,
    within: tt.statusWithin,
    insufficient_history: tt.statusInsufficient,
  };

  const rows = useMemo(() => {
    const all = (data?.items ?? []).filter((row) => !filterItemId || row.item_id === filterItemId);
    if (!alertsOnly) return all;
    return all.filter((row) =>
      metrics.some((key) => {
        const m = row[key];
        return m ? isAlert(m.status) : false;
      }),
    );
  }, [data, alertsOnly, filterItemId, metrics]);

  const purchaseDatesByKey = useMemo(() => {
    const grouped = new Map<string, string[]>();
    for (const mark of purchaseDays) {
      const key = `${mark.itemId}-${mark.siteId}`;
      const dates = grouped.get(key) ?? [];
      if (!dates.includes(mark.day)) dates.push(mark.day);
      grouped.set(key, dates);
    }
    for (const dates of grouped.values()) dates.sort();
    return grouped;
  }, [purchaseDays]);

  const tableColumns = useMemo<TableColumnDef[]>(
    () => [
      { id: "product", label: tt.colProduct, defaultOrder: 0 },
      { id: "site", label: tt.colSite, defaultOrder: 1 },
      { id: "periodStart", label: tt.colPeriodStart, defaultOrder: 2 },
      { id: "periodEnd", label: tt.colPeriodEnd, defaultOrder: 3 },
      { id: "purchaseDates", label: tt.colPurchaseDates, defaultOrder: 4 },
      ...metrics.map((key, index) => ({
        id: key,
        label: columnLabel[key],
        defaultOrder: 5 + index,
      })),
    ],
    [columnLabel, metrics, tt.colPeriodEnd, tt.colPeriodStart, tt.colProduct, tt.colPurchaseDates, tt.colSite],
  );
  const tablePrefs = useTablePrefs("insights.balance", tableColumns, { userId: auth.user_id });
  const sortedRows = useMemo(
    () =>
      tablePrefs.sortRows(rows, (row, columnId) => {
        if (columnId === "product") return row.item_code;
        if (columnId === "site") return row.site_code;
        if (columnId === "periodStart") return row.period_start;
        if (columnId === "periodEnd") return row.period_end;
        if (columnId === "purchaseDates") {
          return purchaseDatesByKey.get(`${row.item_id}-${row.site_id}`)?.[0] ?? null;
        }
        if (
          columnId === "ordered" ||
          columnId === "received" ||
          columnId === "consumed" ||
          columnId === "consumption_purchase_ratio"
        ) {
          const metric = row[columnId];
          if (!metric) return null;
          const value = Number(metric.current);
          return Number.isFinite(value) ? value : null;
        }
        return "";
      }),
    [purchaseDatesByKey, rows, tablePrefs.sort, tablePrefs.sortRows],
  );
  const tablePaging = usePagedList(sortedRows, tablePrefs.pageSize);
  const visibleRows = unpaged ? sortedRows : tablePaging.pageRows;

  const chartRow = useMemo(() => {
    if (rows.length === 0) return null;
    return rows.find((row) => `${row.item_id}-${row.site_id}` === selectedKey) ?? rows[0];
  }, [rows, selectedKey]);

  const balanceMetrics = useMemo(
    () =>
      metrics.filter(
        (key): key is BalanceMetricKey =>
          key !== "consumption_purchase_ratio" && caps.plotMetrics.includes(key),
      ),
    [metrics, caps.plotMetrics],
  );

  const chartUnitPrice = useMemo(() => {
    if (!chartRow) return null;
    const lines = purchaseDays.filter(
      (line) =>
        line.itemId === chartRow.item_id &&
        line.siteId === chartRow.site_id &&
        line.qty > 0,
    );
    const qty = lines.reduce((sum, line) => sum + line.qty, 0);
    const amount = lines.reduce((sum, line) => sum + line.qty * line.unitCost, 0);
    if (qty <= 0 || amount <= 0) return null;
    return { currency: lines[0]?.currency ?? "COP", perUnit: amount / qty };
  }, [chartRow, purchaseDays]);

  /** Purchases for the focused Balance row (or current site/item filters). */
  const purchaseChartLines = useMemo(() => {
    if (chartRow) {
      return purchaseDays.filter(
        (line) => line.itemId === chartRow.item_id && line.siteId === chartRow.site_id,
      );
    }
    return purchaseDays.filter(
      (line) =>
        (!siteId || line.siteId === siteId) && (!filterItemId || line.itemId === filterItemId),
    );
  }, [chartRow, filterItemId, purchaseDays, siteId]);

  const purchaseChartNames = useMemo(
    () => new Map(catalog.map((item) => [item.id, { code: item.code, name: item.name }])),
    [catalog],
  );

  const historyChartRef = useRef<HTMLDivElement | null>(null);
  const tableSectionRef = useRef<HTMLElement | null>(null);
  const focusedRowRef = useRef<HTMLTableRowElement | null>(null);
  const [chartFocus, setChartFocus] = useState<BoughtAheadFocus | null>(null);

  useEffect(() => {
    if (chartRow && balanceMetrics.length > 0 && caps.plotMetrics.length > 0) return;
    setBalanceZoom(1);
  }, [balanceMetrics.length, caps.plotMetrics.length, chartRow]);

  const onBalanceFocusPeriod = useMemo(() => {
    return (focus: BalanceFocusPeriod | null) => {
      if (!focus) {
        setChartFocus(null);
        return;
      }
      setChartFocus({
        periodStart: focus.periodStart,
        itemId: focus.itemId,
        siteCode: focus.siteCode,
        pinned: focus.pinned,
      });
    };
  }, []);

  const tableLinked = Boolean(chartRow && chartFocus?.periodStart);

  useEffect(() => {
    if (!selectedKey || !historyChartRef.current) return;
    const reduceMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    historyChartRef.current.scrollIntoView({
      block: "nearest",
      behavior: reduceMotion ? "auto" : "smooth",
    });
  }, [selectedKey]);

  // When the chart pin lands on a product, bring that row onto the current table page.
  useEffect(() => {
    if (!chartFocus?.pinned || !chartFocus.itemId || unpaged) return;
    const index = sortedRows.findIndex(
      (row) => row.item_id === chartFocus.itemId && row.site_code === chartFocus.siteCode,
    );
    if (index < 0) return;
    const page = Math.floor(index / Math.max(tablePrefs.pageSize, 1));
    if (page !== tablePaging.pageIndex) tablePaging.setPageIndex(page);
  }, [
    chartFocus?.pinned,
    chartFocus?.itemId,
    chartFocus?.siteCode,
    chartFocus?.periodStart,
    sortedRows,
    tablePrefs.pageSize,
    tablePaging.pageIndex,
    tablePaging.setPageIndex,
    unpaged,
  ]);

  useEffect(() => {
    if (!chartFocus?.pinned || !focusedRowRef.current) return;
    const reduceMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    focusedRowRef.current.scrollIntoView({
      block: "nearest",
      behavior: reduceMotion ? "auto" : "smooth",
    });
  }, [chartFocus?.pinned, chartFocus?.periodStart, tablePaging.pageIndex]);

  const alertTotals = useMemo(() => {
    let above = 0;
    let below = 0;
    for (const row of data?.items ?? []) {
      for (const key of metrics) {
        const m = row[key];
        if (!m) continue;
        if (m.status === "above") above += 1;
        if (m.status === "below") below += 1;
      }
    }
    return { above, below };
  }, [data, metrics]);

  const windowSummary = tt.windowSummary
    .replace("{lookback}", String(Math.min(24, Math.max(1, Math.trunc(Number(trackingLookback) || 3)))))
    .replace("{granularity}", trackingGranularity === "week" ? tt.granularityWeek : tt.granularityMonth)
    .replace(
      "{tolerance}",
      trackingMode === "percent" ? `±${formatQty(trackingValue)}%` : `±${formatQty(trackingValue)}σ`,
    );
  const alertSummary = data
    ? tt.windowSummary
        .replace("{lookback}", String(data.lookback_periods))
        .replace("{granularity}", data.granularity === "week" ? tt.granularityWeek : tt.granularityMonth)
        .replace(
          "{tolerance}",
          data.tolerance_mode === "percent"
            ? `±${formatQty(data.tolerance_value)}%`
            : `±${formatQty(data.tolerance_value)}σ`,
        )
    : "";
  const sharedWindow = alertSummary === windowSummary;
  const firstRow = data?.items[0];
  const purchaseChart = useMemo(() => {
    const earliest = purchaseDays.reduce<string | null>((soonest, mark) => {
      if (siteId && mark.siteId !== siteId) return soonest;
      if (filterItemId && mark.itemId !== filterItemId) return soonest;
      return soonest == null || mark.day < soonest ? mark.day : soonest;
    }, null);
    return purchaseView(
      windowPreset,
      chartBucket,
      rangeFrom,
      rangeTo,
      earliest,
      trackingGranularity === "week" ? "week" : "month",
      Number(trackingLookback) || 3,
      monthCount,
    );
  }, [
    chartBucket,
    filterItemId,
    monthCount,
    purchaseDays,
    rangeFrom,
    rangeTo,
    siteId,
    trackingGranularity,
    trackingLookback,
    windowPreset,
  ]);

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

  const presetLabel: Record<WindowPreset, string> = {
    "": tt.windowAlert,
    day: tt.windowDays,
    week: tt.windowWeeks,
    month: tt.windowMonths,
    range: tt.windowDates,
  };
  const unitLabel: Record<ChartUnit, string> = { day: tt.windowDays, week: tt.windowWeeks, month: tt.windowMonths };
  const windowParts = [presetLabel[windowPreset]];
  if (windowPreset === "month") windowParts.push(`${tt.windowLast} ${monthCount || tt.windowAll}`);
  if (windowPreset === "range" && rangeFrom && rangeTo) windowParts.push(`${rangeFrom} – ${rangeTo}`);
  if (windowPreset !== "" && chartBucket && chartBucket !== windowPreset) {
    windowParts.push(`${tt.windowBucket} ${unitLabel[chartBucket]}`);
  }
  const reportSite = sites.find((site) => site.id === siteId);
  const reportItem = catalog.find((item) => item.id === filterItemId);
  const reportSettings: [string, string][] = [
    [tt.windowLabel, windowParts.join(" · ")],
    [tt.periodLabel, period === "current" ? tt.periodCurrent : tt.periodPrevious],
    [tt.siteLabel, reportSite ? `${reportSite.code} · ${reportSite.name}` : tt.allSites],
    [
      tt.itemLabel,
      filterItemId
        ? reportItem
          ? `${reportItem.code} · ${reportItem.name}`
          : (firstRow ? `${firstRow.item_code} · ${firstRow.item_name}` : filterItemId.slice(0, 8))
        : tt.allItems,
    ],
    [
      tt.metricLabel,
      metricFilter === "all"
        ? (caps.tableMetrics.length
            ? caps.tableMetrics.map((m) => columnLabel[m]).join(", ")
            : tt.metricAll)
        : metricFilter === "ordered"
          ? tt.metricOrdered
          : metricFilter === "received"
            ? tt.metricReceived
            : metricFilter === "consumed"
              ? tt.metricConsumed
              : tt.metricRatio,
    ],
    ...(alertsOnly ? ([[tt.alertsOnly, tt.yes]] as [string, string][]) : []),
  ];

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
    <div
      className={embedded ? "space-y-4" : "space-y-6"}
      data-report-pending={loading || !purchasesReady ? "true" : undefined}
    >
      <header className="space-y-3">
        <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
          <div className="min-w-0 max-w-[65ch]">
            <TitleTag
              id={embedded ? "home-balance-heading" : undefined}
              data-report-skip={archive ? "" : undefined}
              className={
                embedded || framed
                  ? "text-xl font-semibold tracking-tight text-balance text-ink"
                  : "text-2xl font-bold tracking-tight text-balance text-ink sm:text-3xl"
              }
            >
              {tt.title}
            </TitleTag>
            {!embedded ? (
              <p className="text-ink-muted mt-2 text-sm leading-relaxed text-pretty sm:text-base">{tt.subtitle}</p>
            ) : (
              <p className="text-ink-muted mt-1.5 text-sm leading-relaxed text-pretty">
                {tt.dashboardBlurb}
              </p>
            )}
          </div>
          <div className="shrink-0">{alertChips}</div>
        </div>
        <form onSubmit={saveDashboard} className="space-y-3">
          <div className="space-y-1 text-sm text-ink-muted">
            {firstRow && alertSummary ? (
              <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="font-medium text-ink">
                  {sharedWindow ? tt.sharedWindowLabel : tt.alertWindowLabel}
                </span>
                <span className="text-pretty">{alertSummary}</span>
                <span className="code text-ink">
                  {tt.periodRange
                    .replace("{start}", firstRow.period_start)
                    .replace("{end}", firstRow.period_end)}
                </span>
              </p>
            ) : null}
            {sharedWindow ? null : (
              <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="font-medium text-ink">{tt.chartBandLabel}</span>
                <span className="text-pretty">{windowSummary}</span>
              </p>
            )}
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" data-report-skip="">
            <label className="space-y-1">
              <span className="block text-sm font-medium">{t.admin.trackingGranularityLabel}</span>
              <select
                className={selectClass}
                value={trackingGranularity}
                onChange={(event) => setTrackingGranularity(event.target.value as TrackingGranularity)}
              >
                <option value="month">{t.admin.trackingMonth}</option>
                <option value="week">{t.admin.trackingWeek}</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="block text-sm font-medium">{t.admin.trackingLookbackLabel}</span>
              <input
                type="number"
                min="1"
                max="24"
                step="1"
                className={selectClass}
                value={trackingLookback}
                onChange={(event) => setTrackingLookback(event.target.value)}
              />
            </label>
            <label className="space-y-1">
              <span className="block text-sm font-medium">{t.admin.trackingToleranceModeLabel}</span>
              <select
                className={selectClass}
                value={trackingMode}
                onChange={(event) => setTrackingMode(event.target.value as TrackingToleranceMode)}
              >
                <option value="percent">{t.admin.trackingModePercent}</option>
                <option value="stddev">{t.admin.trackingModeStddev}</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="block text-sm font-medium">{t.admin.trackingToleranceValueLabel}</span>
              <input
                type="number"
                min="0"
                step="any"
                className={selectClass}
                value={trackingValue}
                onChange={(event) => setTrackingValue(event.target.value)}
              />
            </label>
          </div>
          <div className="flex flex-wrap items-center gap-3" data-report-skip="">
            <button type="submit" className="min-h-9 vp-btn-primary px-3 text-sm disabled:opacity-60">
              {tt.saveDashboard}
            </button>
            {windowSaved ? <p className="text-sm text-ink-muted">{windowSaved}</p> : null}
          </div>
        </form>
        {caps.consumedIsProxy || data?.notes?.includes("consumption_follows_receipts") ? (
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
            <span data-report-skip="">
              {" · "}
              <button
                type="button"
                className="underline underline-offset-2 text-teal hover:text-teal-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
                onClick={() => setItemFilter("")}
              >
                {tt.clearItemFilter}
              </button>
            </span>
          </p>
        ) : null}
      </header>

      {error ? <ErrorPanel title={error.title} guidance={error.guidance} /> : null}

      <dl className="vp-print-config" aria-label={tt.filtersAria}>
        {reportSettings.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>

      <section
        className="text-sm space-y-3 border-b border-line/70 pb-4"
        aria-label={tt.filtersAria}
        data-report-skip=""
      >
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
          {caps.tableMetrics.length > 0 ? (
            <label className="space-y-1 min-w-[9.5rem] flex-1 sm:flex-none">
              <span className="block font-medium">{tt.metricLabel}</span>
              <select
                className={selectClass}
                value={metricFilter}
                onChange={(e) => setMetricFilter(e.target.value as MetricFilter)}
              >
                <option value="all">
                  {caps.tableMetrics.map((m) => columnLabel[m]).join(", ") || tt.metricAll}
                </option>
                {caps.tableMetrics.includes("ordered") ? (
                  <option value="ordered">{tt.metricOrdered}</option>
                ) : null}
                {caps.tableMetrics.includes("received") ? (
                  <option value="received">{tt.metricReceived}</option>
                ) : null}
                {caps.tableMetrics.includes("consumed") ? (
                  <option value="consumed">{tt.metricConsumed}</option>
                ) : null}
                {caps.tableMetrics.includes("consumption_purchase_ratio") ? (
                  <option value="consumption_purchase_ratio">{tt.metricRatio}</option>
                ) : null}
              </select>
            </label>
          ) : null}
          <label className="inline-flex items-center gap-2 min-h-11 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={alertsOnly}
              onChange={(e) => setAlertsOnly(e.target.checked)}
              className="h-5 w-5 accent-[var(--teal)]"
            />
            <span className="font-medium">{tt.alertsOnly}</span>
          </label>
        </div>
      </section>

      {period === "current" ? (
        <p className="vp-inline-warn text-sm leading-relaxed text-pretty py-1">{tt.inProgressHint}</p>
      ) : null}

      <section className="space-y-4" aria-label={tt.chartSectionAria}>
        <div data-report-skip="">
          <ChartWindow
            nameSuffix={archive ? "-pdf" : ""}
            preset={windowPreset}
            rangeFrom={rangeFrom}
            rangeTo={rangeTo}
            bucket={chartBucket}
            monthCount={monthCount}
            copy={tt}
            spanFrom={purchaseDays.reduce<string>((earliest, mark) => {
              if (siteId && mark.siteId !== siteId) return earliest;
              if (filterItemId && mark.itemId !== filterItemId) return earliest;
              if (!earliest || mark.day < earliest) return mark.day;
              return earliest;
            }, "")}
            summaryFrom={
              purchaseChart.range.from <= purchaseChart.range.to ? purchaseChart.range.from : ""
            }
            summaryTo={
              purchaseChart.range.from <= purchaseChart.range.to ? purchaseChart.range.to : ""
            }
            onPreset={setWindowPreset}
            onBucket={setChartBucket}
            onMonthCount={setMonthCount}
            onRangeFrom={setRangeFrom}
            onRangeTo={setRangeTo}
            onFitView={() => setFitToken((token) => token + 1)}
            viewFitted={balanceZoom <= 1}
          />
        </div>
        {/* Balance history is the refined dedicated chart (magnify/resize/scales); Purchases stays as context below. */}
        <div ref={historyChartRef}>
          {caps.plotMetrics.length === 0 ? (
            <p className="text-sm text-ink-muted text-pretty" role="status">
              {tt.chartBalanceModulesOff}
            </p>
          ) : chartRow && data && balanceMetrics.length > 0 ? (
            <BalanceChart
              row={chartRow}
              metrics={balanceMetrics}
              granularity={data.chart_unit ?? purchaseChart.bucket}
              lookback={data.lookback_periods}
              labels={{
                ordered: columnLabel.ordered,
                received: columnLabel.received,
                consumed: columnLabel.consumed,
              }}
              copy={tt}
              unitPrice={chartUnitPrice}
              purchaseDays={purchaseDatesByKey.get(`${chartRow.item_id}-${chartRow.site_id}`) ?? []}
              onFocusPeriod={onBalanceFocusPeriod}
              allowedScales={caps.allowedScales}
              defaultScale={caps.defaultScale}
              showSupplyHemi={caps.showSupplyHemi}
              showBurnHemi={caps.showBurnHemi}
              fitToken={fitToken}
              onZoomChange={setBalanceZoom}
            />
          ) : (
            <p className="text-sm text-ink-muted text-pretty" role="status">
              {tt.chartBalanceEmpty}
            </p>
          )}
          {rows.length > 1 ? (
            <p className="text-sm text-ink-muted mt-2 mb-0">{tt.chartPick}</p>
          ) : null}
        </div>
        <PurchaseChart
          lines={purchaseChartLines}
          names={purchaseChartNames}
          copy={tt}
          window={{
            lookback: Math.min(
              24,
              Math.max(1, Math.trunc(Number(data?.lookback_periods ?? trackingLookback) || 3)),
            ),
            toleranceMode: data?.tolerance_mode ?? trackingMode,
            toleranceValue: Number(data?.tolerance_value ?? trackingValue) || 0,
          }}
          bucket={data?.chart_unit ?? purchaseChart.bucket}
          range={purchaseChart.range}
          caption={
            chartRow
              ? `${chartRow.item_code} · ${chartRow.item_name} · ${chartRow.site_code}`
              : undefined
          }
        />
      </section>

      <BoughtAheadReport
        siteId={siteId}
        itemId={filterItemId || undefined}
        bucket={windowPreset === "week" || windowPreset === "day" ? "week" : "month"}
        range={purchaseChart.range}
        focus={chartRow ? chartFocus : null}
      />

      <section
        ref={tableSectionRef}
        className={`vp-balance-table space-y-2${tableLinked ? " vp-balance-table--linked" : ""}`}
        aria-label={tt.tableSectionAria}
        data-linked={tableLinked ? "true" : undefined}
        data-pinned={chartFocus?.pinned ? "true" : undefined}
      >
        {loading && !data ? (
          <p className="text-sm text-ink-muted" role="status" data-report-pending="true">
            {t.home.balanceLoading}
          </p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-ink-muted text-pretty py-2" role="status">
            {(data?.items.length ?? 0) === 0 ? tt.empty : tt.emptyFiltered}
          </p>
        ) : (
          <>
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
              <h4 className="text-sm font-semibold tracking-tight text-ink m-0">{tt.tableSectionTitle}</h4>
              <div className="flex flex-wrap items-center gap-2">
                {tableLinked && chartFocus?.periodStart ? (
                  <p
                    className="vp-balance-table__focus m-0 text-xs font-medium text-teal-deep"
                    role="status"
                    aria-live="polite"
                  >
                    {tt.tableFocus
                      .replace("{period}", chartFocus.periodStart)
                      .replace("{product}", chartRow?.item_code ?? "")}
                    {chartFocus.pinned ? ` · ${tt.tableFocusPinned}` : ""}
                  </p>
                ) : null}
                <div data-report-skip="">
                  <TablePrefsControl prefs={tablePrefs} labels={t.tablePrefs} />
                </div>
              </div>
            </div>
            {tableLinked ? (
              <p className="text-xs text-ink-muted text-pretty m-0 max-w-[72ch]">{tt.tableFocusNote}</p>
            ) : null}
            <div className="overflow-x-auto border border-line/70 rounded-sm">
              <table className="w-full text-sm">
                <thead className="bg-surface-sunken text-left">
                  <tr>
                    {tablePrefs.visibleColumns.map((col) => (
                      <th key={col.id} className="px-3 py-2.5 font-medium">
                        <TableSortHeader
                          label={col.label}
                          columnId={col.id}
                          sort={tablePrefs.sort}
                          sortable
                          onCycle={tablePrefs.cycleSort}
                        />
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {visibleRows.map((row) => {
                    const selected =
                      chartRow != null &&
                      chartRow.item_id === row.item_id &&
                      chartRow.site_id === row.site_id;
                    const focusMatch =
                      tableLinked &&
                      chartFocus != null &&
                      row.item_id === chartFocus.itemId &&
                      row.site_code === chartFocus.siteCode;
                    const focusPeriod = focusMatch ? chartFocus!.periodStart : null;
                    const chartAxis = focusPeriod
                      ? [...row.chart.map((p) => p.period_start)].sort()
                      : [];
                    const focusAxisIndex = focusPeriod ? chartAxis.indexOf(focusPeriod) : -1;
                    const nextPeriodStart =
                      focusAxisIndex >= 0 ? (chartAxis[focusAxisIndex + 1] ?? null) : null;
                    const allPurchaseDates = purchaseDatesByKey.get(`${row.item_id}-${row.site_id}`) ?? [];
                    const purchaseDates =
                      focusPeriod != null
                        ? allPurchaseDates.filter((day) =>
                            periodContainsDay(focusPeriod, day, nextPeriodStart),
                          )
                        : allPurchaseDates;
                    return (
                      <tr
                        key={`${row.item_id}-${row.site_id}`}
                        ref={focusMatch ? focusedRowRef : undefined}
                        tabIndex={0}
                        aria-selected={selected}
                        data-chart-focus={focusMatch ? "true" : undefined}
                        data-muted={tableLinked && !focusMatch ? "true" : undefined}
                        onClick={() => setSelectedKey(`${row.item_id}-${row.site_id}`)}
                        onKeyDown={(event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            setSelectedKey(`${row.item_id}-${row.site_id}`);
                          }
                        }}
                        className={`vp-balance-table__row align-top cursor-pointer transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-teal ${
                          focusMatch
                            ? "bg-teal-soft/80"
                            : selected
                              ? "bg-teal-soft/70"
                              : "hover:bg-teal-soft/40 active:bg-teal-soft/55"
                        }`}
                      >
                        {tablePrefs.visibleColumns.map((col) => {
                          if (col.id === "product") {
                            const provenance = row.has_alert ? bandProvenance(row, tt) : null;
                            return (
                              <td key={col.id} className="px-3 py-2.5">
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
                                {provenance ? (
                                  <span
                                    className="block text-xs text-ink mt-1"
                                    data-testid="band-provenance"
                                  >
                                    {provenance}
                                  </span>
                                ) : null}
                              </td>
                            );
                          }
                          if (col.id === "site") {
                            return (
                              <td key={col.id} className="px-3 py-2.5">
                                {row.site_code}
                                <span className="block text-xs text-ink-muted break-words">
                                  {row.site_name}
                                </span>
                              </td>
                            );
                          }
                          if (col.id === "periodStart" || col.id === "periodEnd") {
                            const day =
                              focusPeriod && col.id === "periodStart"
                                ? focusPeriod
                                : focusPeriod && col.id === "periodEnd"
                                  ? (nextPeriodStart ?? row.period_end)
                                  : col.id === "periodStart"
                                    ? row.period_start
                                    : row.period_end;
                            return (
                              <td key={col.id} className="px-3 py-2.5">
                                <span className="code text-ink">{day}</span>
                                {focusPeriod && col.id === "periodStart" ? (
                                  <span className="block text-xs text-teal-deep mt-0.5">
                                    {tt.tableFocusPeriod}
                                  </span>
                                ) : null}
                              </td>
                            );
                          }
                          if (col.id === "purchaseDates") {
                            return (
                              <td key={col.id} className="px-3 py-2.5">
                                {purchaseDates.length === 0 ? (
                                  <span className="text-ink-muted">—</span>
                                ) : (
                                  <span className="code text-ink">{purchaseDates.join(", ")}</span>
                                )}
                              </td>
                            );
                          }
                          if (col.id === "ordered" || col.id === "received" || col.id === "consumed") {
                            const focusedMetric =
                              focusPeriod != null ? metricAtPeriod(row, col.id, focusPeriod) : null;
                            const metric = focusedMetric ?? row[col.id];
                            return (
                              <td key={col.id} className="px-3 py-2.5">
                                {focusedMetric == null && focusPeriod != null ? (
                                  <span className="text-ink-muted text-xs">{tt.tableFocusNoSample}</span>
                                ) : (
                                  renderMetric(metric, row.quantity_uom)
                                )}
                                {col.id === "received" && focusPeriod == null ? (
                                  <p className="text-xs text-ink-muted tabular-nums mt-1">
                                    {tt.fromSuppliers} {formatQty(row.received_from_suppliers)} ·{" "}
                                    {tt.fromTransfers} {formatQty(row.received_from_transfers)}
                                  </p>
                                ) : null}
                              </td>
                            );
                          }
                          if (col.id === "consumption_purchase_ratio") {
                            const focusedMetric =
                              focusPeriod != null
                                ? metricAtPeriod(row, "consumption_purchase_ratio", focusPeriod)
                                : null;
                            const ratioMetric = focusedMetric ?? row.consumption_purchase_ratio;
                            return (
                              <td key={col.id} className="px-3 py-2.5">
                                {ratioMetric ? (
                                  renderMetric(ratioMetric, t.feedStorage.ratioUnitless)
                                ) : (
                                  <span className="text-ink-muted">
                                    {focusPeriod ? tt.tableFocusNoSample : "—"}
                                  </span>
                                )}
                              </td>
                            );
                          }
                          return <td key={col.id} className="px-3 py-2.5" />;
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <div className="px-3 pb-3 pt-1" data-report-skip="">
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
          </>
        )}
      </section>
    </div>
  );
}
