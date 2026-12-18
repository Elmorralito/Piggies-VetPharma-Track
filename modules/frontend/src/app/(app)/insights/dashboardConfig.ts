import type { ChartUnit, TrackingGranularity, TrackingToleranceMode } from "@/lib/types";

import type { MonthSpan, WindowPreset } from "./balance/ChartWindow";

export type DashboardConfig = {
  trackingGranularity: TrackingGranularity;
  trackingLookback: string;
  trackingMode: TrackingToleranceMode;
  trackingValue: string;
  windowPreset: WindowPreset;
  monthCount: MonthSpan;
  chartBucket: ChartUnit | "";
  rangeFrom: string;
  rangeTo: string;
  period: "current" | "previous";
  siteId: string;
  itemId: string;
  metricFilter: "all" | "ordered" | "received" | "consumed" | "consumption_purchase_ratio";
  alertsOnly: boolean;
  /** Drop product/site rows whose visible metrics still lack a moving-average baseline. */
  hideInsufficientHistory: boolean;
};

/** What the dashboard shows before anyone has changed or saved a thing. */
export function defaultDashboardConfig(settings: {
  tracking_granularity: TrackingGranularity;
  tracking_lookback_periods: number;
  tracking_tolerance_mode: TrackingToleranceMode;
  tracking_tolerance_value: string;
}): DashboardConfig {
  return {
    trackingGranularity: settings.tracking_granularity,
    trackingLookback: String(settings.tracking_lookback_periods),
    trackingMode: settings.tracking_tolerance_mode,
    trackingValue: settings.tracking_tolerance_value,
    windowPreset: "month",
    monthCount: "",
    chartBucket: "",
    rangeFrom: "",
    rangeTo: "",
    period: "current",
    siteId: "",
    itemId: "",
    metricFilter: "all",
    alertsOnly: false,
    hideInsufficientHistory: false,
  };
}

let printing = false;
const printListeners = new Set<() => void>();

/** True while a print job is being prepared, so tables can show every row instead of one page. */
export function setPrintingDashboard(next: boolean) {
  if (printing === next) return;
  printing = next;
  printListeners.forEach((listener) => listener());
}

export function subscribePrintingDashboard(listener: () => void): () => void {
  printListeners.add(listener);
  return () => printListeners.delete(listener);
}

export function isPrintingDashboard(): boolean {
  return printing;
}

let liveConfig: DashboardConfig | null = null;

/** The Balance report on screen publishes what it is showing, so a printed copy can match it. */
export function publishLiveDashboardConfig(config: DashboardConfig | null) {
  liveConfig = config;
}

export function liveDashboardConfig(): DashboardConfig | null {
  return liveConfig;
}

function keyFor(userId: string): string {
  return `vp.dashboard.config.${userId}`;
}

function isPreset(value: unknown): value is WindowPreset {
  return value === "" || value === "day" || value === "week" || value === "month" || value === "range";
}

function isMonthSpan(value: unknown): value is MonthSpan {
  return value === "" || value === "1" || value === "3" || value === "6" || value === "12";
}

function isBucket(value: unknown): value is ChartUnit | "" {
  return value === "" || value === "day" || value === "week" || value === "month";
}

export function readDashboardConfig(userId: string | null | undefined): DashboardConfig | null {
  if (!userId || typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(keyFor(userId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<DashboardConfig>;
    if (parsed.trackingGranularity !== "week" && parsed.trackingGranularity !== "month") return null;
    if (parsed.trackingMode !== "percent" && parsed.trackingMode !== "stddev") return null;
    if (!isPreset(parsed.windowPreset) || !isMonthSpan(parsed.monthCount) || !isBucket(parsed.chartBucket)) return null;
    if (parsed.period !== "current" && parsed.period !== "previous") return null;
    if (
      parsed.metricFilter !== "all" &&
      parsed.metricFilter !== "ordered" &&
      parsed.metricFilter !== "received" &&
      parsed.metricFilter !== "consumed" &&
      parsed.metricFilter !== "consumption_purchase_ratio"
    ) {
      return null;
    }
    return {
      trackingGranularity: parsed.trackingGranularity,
      trackingLookback: String(parsed.trackingLookback ?? "3"),
      trackingMode: parsed.trackingMode,
      trackingValue: String(parsed.trackingValue ?? "0"),
      windowPreset: parsed.windowPreset,
      monthCount: parsed.monthCount,
      chartBucket: parsed.chartBucket,
      rangeFrom: typeof parsed.rangeFrom === "string" ? parsed.rangeFrom : "",
      rangeTo: typeof parsed.rangeTo === "string" ? parsed.rangeTo : "",
      period: parsed.period,
      siteId: typeof parsed.siteId === "string" ? parsed.siteId : "",
      itemId: typeof parsed.itemId === "string" ? parsed.itemId : "",
      metricFilter: parsed.metricFilter,
      alertsOnly: parsed.alertsOnly === true,
      hideInsufficientHistory: parsed.hideInsufficientHistory === true,
    };
  } catch {
    return null;
  }
}

export function writeDashboardConfig(userId: string, config: DashboardConfig) {
  localStorage.setItem(keyFor(userId), JSON.stringify(config));
}
