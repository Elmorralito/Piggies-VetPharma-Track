"use client";

import {
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";

import { useLocale } from "@/i18n/LocaleProvider";
import type { MessageCatalog } from "@/i18n/messages/en_US";
import type { BalanceScaleMode } from "@/lib/balanceCapabilities";
import type { ChartMetricBand, ChartUnit, TrackingRow } from "@/lib/types";

type MetricKey = "ordered" | "received" | "consumed";
type AlertKind = "spike" | "under" | "low_replenish" | "overdue";
/** Y-axis encoding for the divergent Balance history chart. */
export type ScaleMode = BalanceScaleMode;

const SCALE_MODES: readonly ScaleMode[] = ["absolute", "baseline_pct", "delta", "delta_pct", "log"];

/** Calm Workshop data hues — color + pattern (hatch) so series stay distinct. */
const SERIES: Record<MetricKey, { fill: string; hatch?: boolean }> = {
  ordered: { fill: "var(--bh-ordered, var(--teal-deep))", hatch: true },
  received: { fill: "var(--bh-received, var(--chart-amber))", hatch: false },
  consumed: { fill: "var(--bh-consumed, var(--chart-hot))" },
};

const ALERT_CRIMSON = "color-mix(in srgb, var(--chart-hot) 82%, #4a0c0c)";
const ALERT_AMBER = "var(--warn)";

const W = 640;
const H_DEFAULT = 300;
const H_MIN = 220;
const H_MAX = 720;
const ZOOM_MAX = 8;
const PAD = { l: 44, r: 14, t: 18, b: 44 };

/** Normal burn band on the consumption (negative) side, as % of MA. */
const BAND_INNER = 75;
const BAND_OUTER = 125;
const SPIKE_WOW = 30;
const SPIKE_PCT = 125;
const UNDER_WOW = -40;
const LOW_REPLENISH_PCT = 70;

type Point = {
  start: string;
  quantity: number;
  isCurrent: boolean;
  band: { baseline: number | null; lower: number | null; upper: number | null };
};

function formatQty(value: number): string {
  return value.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function formatPct(value: number, digits = 0): string {
  return `${value.toLocaleString(undefined, { maximumFractionDigits: digits, signDisplay: "exceptZero" })}%`;
}

/** Round domain up to 1 / 2 / 2.5 / 5 × 10ⁿ so axis labels stay short. */
function niceCeil(value: number): number {
  if (!Number.isFinite(value) || value <= 0) return 1;
  const exp = 10 ** Math.floor(Math.log10(value));
  const n = value / exp;
  const nice = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10;
  return nice * exp;
}

/**
 * Peak for one side of a divergent axis. Uses high percentiles so a single
 * extreme (e.g. a multi-week receipt at 5 000% of MA) does not own the scale.
 */
function robustPeak(magnitudes: number[], floor: number): number {
  const sorted = magnitudes.filter((v) => Number.isFinite(v) && v > 0).sort((a, b) => a - b);
  if (sorted.length === 0) return niceCeil(floor);
  const at = (p: number) =>
    sorted[Math.min(sorted.length - 1, Math.max(0, Math.ceil(p * sorted.length) - 1))]!;
  const p75 = at(0.75);
  const p85 = at(0.85);
  const p92 = at(0.92);
  const max = sorted[sorted.length - 1]!;
  let peak = Math.max(floor, p75 * 1.35, p85 * 1.15);
  if (max <= peak * 1.4) peak = Math.max(peak, max);
  else peak = Math.max(peak, Math.min(p92 * 1.12, peak * 2.0));
  return niceCeil(peak);
}

function domainFloor(mode: ScaleMode, sample: number[]): number {
  if (mode === "baseline_pct") return BAND_OUTER;
  if (mode === "delta_pct") return 40;
  if (mode === "log") return Math.log10(2);
  // Totals / PoP Δ: soft floor from the bulk of that side so empty sides stay calm.
  if (sample.length === 0) return 1;
  const sorted = [...sample].sort((a, b) => a - b);
  const mid = sorted[Math.floor(sorted.length / 2)]!;
  return Math.max(1, mid * 0.15);
}

function fitDivergentDomains(
  plots: Array<number | null>,
  mode: ScaleMode,
): { maxUp: number; maxDown: number } {
  const ups: number[] = [];
  const downs: number[] = [];
  for (const plot of plots) {
    if (plot == null || plot === 0) continue;
    if (plot > 0) ups.push(plot);
    else downs.push(Math.abs(plot));
  }
  return {
    maxUp: robustPeak(ups, domainFloor(mode, ups)),
    maxDown: robustPeak(downs, domainFloor(mode, downs)),
  };
}

function sideTicks(peak: number, sign: 1 | -1, extra: number[] = []): number[] {
  const mid = peak / 2;
  const values = [peak, mid, ...extra.map((v) => Math.abs(v))]
    .filter((v, i, all) => v > 0 && all.indexOf(v) === i && v <= peak + 0.01)
    .sort((a, b) => b - a);
  return values.map((v) => sign * v);
}

function compactAxisNumber(value: number): string {
  const abs = Math.abs(value);
  const sign = value < 0 ? "−" : "";
  if (abs >= 1_000_000) {
    const m = abs / 1_000_000;
    return `${sign}${m >= 10 ? m.toFixed(0) : m.toFixed(1).replace(/\.0$/, "")}M`;
  }
  if (abs >= 1_000) {
    const k = abs / 1_000;
    return `${sign}${k >= 10 ? k.toFixed(0) : k.toFixed(1).replace(/\.0$/, "")}k`;
  }
  if (abs >= 100) return `${sign}${Math.round(abs)}`;
  if (Number.isInteger(abs) || abs >= 10) return `${sign}${Math.round(abs)}`;
  return `${sign}${abs.toFixed(1).replace(/\.0$/, "")}`;
}

/** Axis % labels — prefer 1.2k% over +1,234%. */
function compactAxisPct(value: number): string {
  if (Math.abs(value) < 0.5) return "0%";
  const abs = Math.abs(value);
  const sign = value < 0 ? "−" : "";
  if (abs >= 10_000) return `${sign}${Math.round(abs / 1000)}k%`;
  if (abs >= 1000) {
    const k = abs / 1000;
    return `${sign}${k >= 10 ? k.toFixed(0) : k.toFixed(1).replace(/\.0$/, "")}k%`;
  }
  return `${sign}${Math.round(abs)}%`;
}

function compactQty(value: number): string {
  return compactAxisNumber(value);
}

function numOrNull(value: string | null | undefined): number | null {
  if (value == null || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function bandOf(
  pointBand: ChartMetricBand | undefined,
  fallback?: {
  baseline: string | null;
  lower: string | null;
  upper: string | null;
  },
): Point["band"] {
  return {
    baseline: numOrNull(pointBand?.baseline ?? fallback?.baseline),
    lower: numOrNull(pointBand?.lower ?? fallback?.lower),
    upper: numOrNull(pointBand?.upper ?? fallback?.upper),
  };
}

function periodContains(start: string, day: string, granularity: ChartUnit, nextStart: string | null): boolean {
  if (granularity === "day") return start === day;
  if (nextStart) return day >= start && day < nextStart;
  return day >= start;
}

function datesInPeriod(
  start: string,
  index: number,
  axis: string[],
  days: readonly string[],
  granularity: ChartUnit,
): string[] {
  const next = axis[index + 1] ?? null;
  return [...new Set(days.filter((day) => periodContains(start, day, granularity, next)))].sort();
}

function axisTick(
  start: string,
  index: number,
  axis: string[],
  days: readonly string[],
  granularity: ChartUnit,
  locale: string,
): string {
  const dates = datesInPeriod(start, index, axis, days, granularity);
  if (dates.length === 0) return periodLabel(start, granularity, locale);
  if (dates.length === 1) return dates[0];
  return `${dates[0]} +${dates.length - 1}`;
}

function periodLabel(iso: string, granularity: ChartUnit, locale: string): string {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(year, (month || 1) - 1, day || 1));
  const tag = locale === "es_LATAM" ? "es" : "en";
  if (granularity === "month") {
    return date.toLocaleDateString(tag, { month: "short", year: "2-digit", timeZone: "UTC" });
  }
  return date.toLocaleDateString(tag, { month: "short", day: "numeric", timeZone: "UTC" });
}

function daysPerPeriod(granularity: ChartUnit): number {
  if (granularity === "day") return 1;
  if (granularity === "week") return 7;
  return 30;
}

/** Calendar-aware period seams — year/month read louder than routine slot edges. */
function periodSeam(
  start: string,
  prev: string,
  granularity: ChartUnit,
): "year" | "month" | "quarter" | "slot" {
  const [y, m] = start.split("-").map(Number);
  const [py, pm] = prev.split("-").map(Number);
  if (y !== py) return "year";
  if (m !== pm) return "month";
  if (granularity === "month" && ((m || 1) - 1) % 3 === 0) return "quarter";
  return "slot";
}

function pointsFor(row: TrackingRow, key: MetricKey): Point[] {
  if (row.chart.length > 0) {
    return row.chart.map((point, index) => {
      const pointBand =
        key === "ordered" ? point.ordered_band : key === "received" ? point.received_band : point.consumed_band;
      return {
        start: point.period_start,
        quantity: Number(point[key]) || 0,
        isCurrent: index === row.chart.length - 1,
        band: bandOf(pointBand),
      };
    });
  }
  const metric = row[key];
  const history: Point[] = metric.history.map((point) => ({
    start: point.period_start,
    quantity: Number(point.quantity) || 0,
    isCurrent: false,
    band: { baseline: null, lower: null, upper: null },
  }));
  history.push({
    start: row.period_start,
    quantity: Number(metric.current) || 0,
    isCurrent: true,
    band: bandOf(undefined, metric),
  });
  return history;
}

/** Forward-then-back fill so every period can normalize against consumption MA. */
function fillBaselines(raw: Array<number | null>): Array<number | null> {
  const out: Array<number | null> = raw.map(() => null);
  let last: number | null = null;
  for (let i = 0; i < raw.length; i += 1) {
    const v = raw[i];
    if (v != null && v > 0) last = v;
    out[i] = last;
  }
  let next: number | null = null;
  for (let i = raw.length - 1; i >= 0; i -= 1) {
    const v = raw[i];
    if (v != null && v > 0) next = v;
    if (out[i] == null) out[i] = next;
  }
  return out;
}

function pctOfBaseline(value: number, baseline: number | null): number | null {
  if (baseline == null || baseline <= 0) return null;
  return (value / baseline) * 100;
}

function wowPct(current: number, previous: number | undefined): number | null {
  if (previous == null) return null;
  if (previous === 0) return current === 0 ? 0 : null;
  return ((current - previous) / previous) * 100;
}

function isQuietPeriod(ordered: number, received: number, consumed: number): boolean {
  return ordered <= 0 && received <= 0 && consumed <= 0;
}

/** Magnitude (or signed delta) before metric polarity is applied. */
function encodeValue(
  mode: ScaleMode,
  value: number,
  index: number,
  series: number[],
  baseline: number | null,
): number | null {
  if (mode === "absolute") return value;
  if (mode === "baseline_pct") return pctOfBaseline(value, baseline);
  if (mode === "log") return value > 0 ? Math.log10(1 + value) : null;
  if (mode === "delta") return index === 0 ? null : value - (series[index - 1] ?? 0);
  if (mode === "delta_pct") return index === 0 ? null : wowPct(value, series[index - 1]);
  return value;
}

/** Map encoded value onto divergent axis: supply +, consume − (except PoP modes = true signed Δ). */
function signedPlot(mode: ScaleMode, key: MetricKey, encoded: number): number {
  if (mode === "delta" || mode === "delta_pct") return encoded;
  return key === "consumed" ? -Math.abs(encoded) : Math.abs(encoded);
}

function isPolarityMode(mode: ScaleMode): boolean {
  return mode === "absolute" || mode === "baseline_pct" || mode === "log";
}

function scaleLabelKey(mode: ScaleMode): keyof MessageCatalog["tracking"] {
  if (mode === "absolute") return "chartScaleAbsolute";
  if (mode === "baseline_pct") return "chartScalePct";
  if (mode === "delta") return "chartScaleDelta";
  if (mode === "delta_pct") return "chartScaleDeltaPct";
  return "chartScaleLog";
}

function scaleNoteKey(mode: ScaleMode): keyof MessageCatalog["tracking"] {
  if (mode === "absolute") return "chartBalanceNoteAbsolute";
  if (mode === "baseline_pct") return "chartBalanceNote";
  if (mode === "delta") return "chartBalanceNoteDelta";
  if (mode === "delta_pct") return "chartBalanceNoteDeltaPct";
  return "chartBalanceNoteLog";
}

export type UnitPrice = { currency: string; perUnit: number };

export type BalanceFocusPeriod = {
  periodStart: string;
  index: number;
  pinned: boolean;
  itemId: string;
  siteCode: string;
};

type Props = {
  row: TrackingRow;
  metrics: readonly MetricKey[];
  granularity: ChartUnit;
  lookback: number;
  labels: Record<MetricKey, string>;
  copy: MessageCatalog["tracking"];
  unitPrice?: UnitPrice | null;
  purchaseDays?: readonly string[];
  /** Emits the scrubbed/pinned period so sibling reports can sync (e.g. Purchases that rose). */
  onFocusPeriod?: (focus: BalanceFocusPeriod | null) => void;
  /** Scales offered for this tenant’s module set (defaults to all). */
  allowedScales?: readonly ScaleMode[];
  defaultScale?: ScaleMode;
  /** Controlled scale. The parent keeps it across refetches, which remount this chart. */
  scale?: ScaleMode;
  /** Called when the viewer picks a scale (PoP changes the bucket to months upstream). */
  onScaleChange?: (mode: ScaleMode) => void;
  showSupplyHemi?: boolean;
  showBurnHemi?: boolean;
  /** Parent increments this (“Todo en vista”) to reset zoom/pan to the full window. */
  fitToken?: number;
  /** Reports zoom level so a shared “all in view” control can stay in sync. */
  onZoomChange?: (zoom: number) => void;
};

/**
 * Center-zero divergent Balance history with selectable Y encodings:
 * absolute totals, % of consumption MA, period-over-period Δ / Δ%, and log10(1+qty).
 */
export function BalanceChart({
  row,
  metrics,
  granularity,
  lookback,
  labels,
  copy,
  unitPrice: _unitPrice = null,
  purchaseDays = [],
  onFocusPeriod,
  allowedScales = SCALE_MODES,
  defaultScale = "baseline_pct",
  scale: scaleProp,
  onScaleChange,
  showSupplyHemi = true,
  showBurnHemi = true,
  fitToken = 0,
  onZoomChange,
}: Props) {
  const { locale } = useLocale();
  const hatchId = useId();
  const svgRef = useRef<SVGSVGElement | null>(null);
  const touchPinRef = useRef(false);
  const resizeDragRef = useRef<{ startY: number; startH: number } | null>(null);
  const prevViewStartRef = useRef(0);
  const [hover, setHover] = useState<number | null>(null);
  const [pinned, setPinned] = useState(false);
  const [pinIndex, setPinIndex] = useState<number | null>(null);
  const [ownScale, setOwnScale] = useState<ScaleMode>(() =>
    allowedScales.includes(defaultScale) ? defaultScale : (allowedScales[0] ?? "absolute"),
  );
  const scaleMode = scaleProp ?? ownScale;
  const setScaleMode = (mode: ScaleMode) => {
    setOwnScale(mode);
    onScaleChange?.(mode);
  };
  const [plotH, setPlotH] = useState(H_DEFAULT);

  useEffect(() => {
    if (allowedScales.includes(scaleMode)) return;
    setOwnScale(allowedScales.includes(defaultScale) ? defaultScale : (allowedScales[0] ?? "absolute"));
    // A controlled scale this tenant cannot show falls back; the parent hears about it on the next pick.
  }, [allowedScales, defaultScale, scaleMode]);
  const [zoom, setZoom] = useState(1);
  /** CSS % of viewBox width — FLIP residual while the window slides under scrub. */
  const [panShiftPct, setPanShiftPct] = useState(0);
  const [panSettling, setPanSettling] = useState(false);
  const [panDir, setPanDir] = useState<"start" | "end" | null>(null);

  const pointsByMetric = useMemo(() => {
    const map = new Map<MetricKey, Point[]>();
    for (const key of metrics) map.set(key, pointsFor(row, key));
    if (!map.has("consumed")) map.set("consumed", pointsFor(row, "consumed"));
    if (!map.has("ordered")) map.set("ordered", pointsFor(row, "ordered"));
    if (!map.has("received")) map.set("received", pointsFor(row, "received"));
    return map;
  }, [row, metrics]);

  const axis = useMemo(() => {
    const starts = new Set<string>();
    for (const points of pointsByMetric.values()) {
      for (const point of points) starts.add(point.start);
    }
    return [...starts].sort();
  }, [pointsByMetric]);

  const seriesMap = useMemo(() => {
    const keys: MetricKey[] = ["ordered", "received", "consumed"];
    const map = new Map<MetricKey, { values: number[]; baselines: Array<number | null> }>();
    for (const key of keys) {
      const byStart = new Map((pointsByMetric.get(key) ?? []).map((point) => [point.start, point]));
      map.set(key, {
        values: axis.map((start) => byStart.get(start)?.quantity ?? 0),
        baselines: axis.map((start) => byStart.get(start)?.band.baseline ?? null),
      });
    }
    return map;
  }, [axis, pointsByMetric]);

  const consumptionBaseline = useMemo(
    () => fillBaselines(seriesMap.get("consumed")?.baselines ?? []),
    [seriesMap],
  );

  const displaySeries = useMemo(() => {
    return metrics.map((key) => {
      const values = seriesMap.get(key)?.values ?? [];
      const encoded = values.map((value, index) =>
        encodeValue(scaleMode, value, index, values, consumptionBaseline[index] ?? null),
      );
      const plots = encoded.map((value) => (value == null ? null : signedPlot(scaleMode, key, value)));
      return { key, values, encoded, plots };
    });
  }, [metrics, seriesMap, consumptionBaseline, scaleMode]);

  const orderedValues = seriesMap.get("ordered")?.values ?? [];
  const receivedValues = seriesMap.get("received")?.values ?? [];
  const consumedValues = seriesMap.get("consumed")?.values ?? [];

  const overdueGaps = useMemo(() => {
    const gaps = new Array<boolean>(axis.length).fill(false);
    const receivedPct = receivedValues.map((value, index) =>
      pctOfBaseline(value, consumptionBaseline[index] ?? null),
    );
    let lastReceipt = -1;
    let coveragePeriods = 0;
    for (let i = 0; i < axis.length; i += 1) {
      const pct = receivedPct[i];
      if (pct != null && pct > 0 && (receivedValues[i] ?? 0) > 0) {
        lastReceipt = i;
        coveragePeriods = Math.max(1, Math.ceil(pct / 100));
        continue;
      }
      if (lastReceipt < 0) continue;
      const elapsed = i - lastReceipt;
      if (elapsed > coveragePeriods) gaps[i] = true;
    }
    return gaps;
  }, [axis.length, receivedValues, consumptionBaseline]);

  const alertsByIndex = useMemo(() => {
    return axis.map((_, index) => {
      const kinds: AlertKind[] = [];
      const consumed = consumedValues[index] ?? 0;
      const prevConsumed = index > 0 ? consumedValues[index - 1] : undefined;
      const consumedPct = pctOfBaseline(consumed, consumptionBaseline[index] ?? null);
      const consumedWow = wowPct(consumed, prevConsumed);
      const quiet = isQuietPeriod(orderedValues[index] ?? 0, receivedValues[index] ?? 0, consumed);
      const prevQuiet =
        index > 0
          ? isQuietPeriod(orderedValues[index - 1] ?? 0, receivedValues[index - 1] ?? 0, prevConsumed ?? 0)
          : false;

      if (
        consumedPct != null &&
        (consumedPct > SPIKE_PCT || (consumedWow != null && consumedWow > SPIKE_WOW))
      ) {
        kinds.push("spike");
      }
      if (
        !quiet &&
        !prevQuiet &&
        consumedWow != null &&
        consumedWow < UNDER_WOW &&
        !(consumed === 0 && (prevConsumed ?? 0) === 0)
      ) {
        kinds.push("under");
      }

      for (const key of ["ordered", "received"] as const) {
        const value = (key === "ordered" ? orderedValues : receivedValues)[index] ?? 0;
        const pct = pctOfBaseline(value, consumptionBaseline[index] ?? null);
        if (value > 0 && pct != null && pct < LOW_REPLENISH_PCT) {
          kinds.push("low_replenish");
          break;
        }
      }

      if (overdueGaps[index]) kinds.push("overdue");
      return kinds;
    });
  }, [axis, consumedValues, orderedValues, receivedValues, consumptionBaseline, overdueGaps]);

  const latest = Math.max(axis.length - 1, 0);
  const active = hover == null ? latest : Math.min(hover, latest);

  useEffect(() => {
    setHover(null);
    setPinned(false);
    setPinIndex(null);
    setZoom(1);
  }, [row.item_id, row.site_id, granularity, axis.length, scaleMode]);

  useEffect(() => {
    if (fitToken <= 0) return;
    setZoom(1);
    setPanShiftPct(0);
    setPanSettling(false);
    setPanDir(null);
  }, [fitToken]);

  useEffect(() => {
    onZoomChange?.(zoom);
  }, [onZoomChange, zoom]);

  function releasePin(keepHoverAt: number | null = null) {
    setPinned(false);
    setPinIndex(null);
    setHover(keepHoverAt);
  }

  function pinAt(index: number) {
    setHover(index);
    setPinIndex(index);
    setPinned(true);
  }

  /** Same focused period again → unpin; otherwise pin that period. */
  function togglePinAt(clientX: number, svg: SVGSVGElement) {
    const index = indexFromClientX(clientX, svg);
    const focused = pinIndex ?? active;
    if (pinned && index === focused) {
      releasePin(index);
      return;
    }
    pinAt(index);
  }

  useEffect(() => {
    if (!onFocusPeriod) return;
    // Idle chart still highlights the latest period locally, but only scrub/pin
    // should drive sibling reports — otherwise the rise table collapses to "latest".
    if (axis.length === 0 || (hover == null && !pinned)) {
      onFocusPeriod(null);
      return;
    }
    const periodStart = axis[active];
    if (!periodStart) {
      onFocusPeriod(null);
      return;
    }
    onFocusPeriod({
      periodStart,
      index: active,
      pinned,
      itemId: row.item_id,
      siteCode: row.site_code,
    });
  }, [onFocusPeriod, axis, active, hover, pinned, row.item_id, row.site_code]);

  useEffect(() => {
    return () => {
      onFocusPeriod?.(null);
    };
  }, [onFocusPeriod]);

  /** Asymmetric domains for every Y scale — each side fits its own typical range. */
  const { maxUp, maxDown } = useMemo(() => {
    const plots = displaySeries.flatMap((item) => item.plots);
    return fitDivergentDomains(plots, scaleMode);
  }, [displaySeries, scaleMode]);

  const H = plotH;
  const innerW = W - PAD.l - PAD.r;
  const innerH = H - PAD.t - PAD.b;
  /** Split plot height by domain weight so a quiet side does not waste half the chart. */
  const upH = (() => {
    const span = maxUp + maxDown;
    const ratio = span > 0 ? maxUp / span : 0.5;
    return Math.max(innerH * 0.3, Math.min(innerH * 0.7, innerH * ratio));
  })();
  const downH = innerH - upH;
  const yZero = PAD.t + upH;

  /** Horizontal magnify: show a window of periods centered on the focus. */
  const viewCount =
    zoom <= 1 || axis.length === 0
      ? axis.length
      : Math.max(12, Math.min(axis.length, Math.ceil(axis.length / zoom)));
  const viewStart = (() => {
    if (viewCount >= axis.length) return 0;
    const half = Math.floor(viewCount / 2);
    const start = Math.max(0, active - half);
    return Math.min(start, Math.max(0, axis.length - viewCount));
  })();
  const viewEnd = Math.min(axis.length, viewStart + viewCount);
  const viewLen = Math.max(viewEnd - viewStart, 1);
  /** Extra periods for pan continuity so FLIP does not flash empty edges. */
  const drawPad = zoom > 1 ? 2 : 0;
  const drawStart = Math.max(0, viewStart - drawPad);
  const drawEnd = Math.min(axis.length, viewEnd + drawPad);
  const inView = (index: number) => index >= drawStart && index < drawEnd;
  const canPanStart = zoom > 1 && viewStart > 0;
  const canPanEnd = zoom > 1 && viewEnd < axis.length;
  const edgeBias = (() => {
    if (zoom <= 1 || viewLen <= 1) return "none" as const;
    const local = (active - viewStart) / Math.max(viewLen - 1, 1);
    if (local <= 0.32) return canPanStart ? ("start" as const) : ("start-limit" as const);
    if (local >= 0.68) return canPanEnd ? ("end" as const) : ("end-limit" as const);
    if (canPanStart && canPanEnd) return "both" as const;
    if (canPanStart) return "start-hint" as const;
    if (canPanEnd) return "end-hint" as const;
    return "none" as const;
  })();

  const dense = viewLen >= 36;
  const slot = viewLen <= 1 ? innerW : innerW / viewLen;

  useLayoutEffect(() => {
    const prev = prevViewStartRef.current;
    if (prev === viewStart) return;
    const deltaSlots = viewStart - prev;
    prevViewStartRef.current = viewStart;
    if (zoom <= 1 || Math.abs(deltaSlots) < 1) {
      setPanShiftPct(0);
      setPanSettling(false);
      setPanDir(null);
      return;
    }
    const reduceMotion =
      typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduceMotion) {
      setPanShiftPct(0);
      setPanSettling(false);
      setPanDir(null);
      return;
    }
    const pct = (deltaSlots * slot * 100) / W;
    setPanDir(deltaSlots > 0 ? "end" : "start");
    setPanSettling(false);
    setPanShiftPct(pct);
    let settleId = 0;
    const clearId = window.setTimeout(() => {
      settleId = window.requestAnimationFrame(() => {
        setPanSettling(true);
        setPanShiftPct(0);
      });
    }, 16);
    const doneId = window.setTimeout(() => {
      setPanSettling(false);
      setPanDir(null);
    }, 300);
    return () => {
      window.clearTimeout(clearId);
      window.clearTimeout(doneId);
      window.cancelAnimationFrame(settleId);
    };
  }, [viewStart, slot, zoom]);
  const focusWidth = dense
    ? Math.min(Math.max(slot * 3.2, 14), 22)
    : Math.max(slot * (viewLen > 24 ? 0.88 : 0.82), 8);
  const nestWidth = Math.max(slot * (dense ? 0.92 : 0.82), dense ? 2.5 : 6);

  const xCenter = (index: number) =>
    PAD.l + (viewLen <= 1 ? innerW / 2 : slot * (index - viewStart) + slot / 2);

  function clusterWidth(index: number): number {
    return index === active ? focusWidth : nestWidth;
  }

  function barBox(index: number, key: MetricKey, supplyIndex: number, supplyCount: number): { x: number; width: number } {
    const widthAvail = clusterWidth(index);
    if (key === "consumed" && isPolarityMode(scaleMode)) {
      const width = Math.max(widthAvail * (dense && index !== active ? 0.72 : 0.9), 1.25);
      return { x: xCenter(index) - width / 2, width };
    }
    const peerCount = isPolarityMode(scaleMode) ? supplyCount : metrics.length;
    const peerIndex = isPolarityMode(scaleMode) ? supplyIndex : metrics.indexOf(key);
    const grouped = !dense || index === active || peerCount === 1;
    if (grouped) {
      const gap = peerCount > 1 ? Math.min(1.5, widthAvail * 0.08) : 0;
      const width = Math.max((widthAvail - gap * (peerCount - 1)) / peerCount, 1.5);
      return {
        x: xCenter(index) - widthAvail / 2 + Math.max(peerIndex, 0) * (width + gap),
        width,
      };
    }
    const scale = peerCount === 1 ? 1 : 1 - Math.max(peerIndex, 0) * (0.5 / Math.max(peerCount - 1, 1));
    const width = Math.max(widthAvail * scale, 1.25);
    return { x: xCenter(index) - width / 2, width };
  }

  /** Map signed plot value with independent up/down domains and weighted halves. */
  const yAt = (signed: number) => {
    if (signed === 0) return yZero;
    if (signed > 0) return yZero - (Math.min(signed, maxUp) / maxUp) * upH;
    return yZero + (Math.min(Math.abs(signed), maxDown) / maxDown) * downH;
  };

  function formatTick(tick: number): string {
    if (Math.abs(tick) < 1e-9) {
      return scaleMode === "baseline_pct" || scaleMode === "delta_pct" ? "0%" : "0";
    }
    if (scaleMode === "baseline_pct" || scaleMode === "delta_pct") return compactAxisPct(tick);
    if (scaleMode === "log") {
      const qty = Math.pow(10, Math.abs(tick)) - 1;
      const label = compactAxisNumber(qty);
      return tick < 0 ? `−${label}` : label;
    }
    return compactAxisNumber(tick);
  }

  const tickStep = Math.max(1, Math.ceil(viewLen / (dense ? 5 : 8)));
  const yTicks = useMemo(() => {
    const bandExtras =
      scaleMode === "baseline_pct"
        ? maxDown <= 250
          ? [-BAND_INNER, -100, -BAND_OUTER]
          : [-100]
        : [];
    const up = sideTicks(maxUp, 1);
    const down = sideTicks(maxDown, -1, bandExtras);
    return [...up, 0, ...down].filter((value, index, all) => all.indexOf(value) === index);
  }, [scaleMode, maxUp, maxDown]);

  const supplyKeys = metrics.filter((key) => key !== "consumed");
  const showConsumed = metrics.includes("consumed");
  const showBand = scaleMode === "baseline_pct" && showConsumed;

  function indexFromClientX(clientX: number, svg: SVGSVGElement) {
    const rect = svg.getBoundingClientRect();
    if (rect.width <= 0 || axis.length === 0) return latest;
    const svgX = ((clientX - rect.left) / rect.width) * W;
    const local = Math.floor((svgX - PAD.l) / slot);
    return Math.max(viewStart, Math.min(viewEnd - 1, viewStart + local));
  }

  function scrub(clientX: number, svg: SVGSVGElement) {
    if (pinned) return;
    setHover(indexFromClientX(clientX, svg));
  }

  function bumpZoom(delta: number) {
    setZoom((prev) => Math.max(1, Math.min(ZOOM_MAX, prev + delta)));
  }

  function onResizePointerDown(event: ReactPointerEvent<HTMLDivElement>) {
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    resizeDragRef.current = { startY: event.clientY, startH: plotH };
  }

  function onResizePointerMove(event: ReactPointerEvent<HTMLDivElement>) {
    const drag = resizeDragRef.current;
    if (!drag) return;
    const next = Math.round(drag.startH + (event.clientY - drag.startY));
    setPlotH(Math.max(H_MIN, Math.min(H_MAX, next)));
  }

  function onResizePointerUp(event: ReactPointerEvent<HTMLDivElement>) {
    resizeDragRef.current = null;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  }

  const dpp = daysPerPeriod(granularity);
  const activeAlerts = alertsByIndex[active] ?? [];

  const lastReceiptIndex = (() => {
    for (let i = active; i >= 0; i -= 1) {
      if ((receivedValues[i] ?? 0) > 0) return i;
    }
    return -1;
  })();

  const replenishMeta = (() => {
    if (lastReceiptIndex < 0) return null;
    const receiptPct = pctOfBaseline(
      receivedValues[lastReceiptIndex] ?? 0,
      consumptionBaseline[lastReceiptIndex] ?? null,
    );
    const expectedPeriods = Math.max(1, Math.ceil((receiptPct ?? 100) / 100));
    const elapsedPeriods = active - lastReceiptIndex;
    const elapsedDays = elapsedPeriods * dpp;
    const expectedDays = expectedPeriods * dpp;
    const overdueDays = Math.max(0, elapsedDays - expectedDays);
    return { elapsedDays, expectedDays, overdueDays, elapsedPeriods, expectedPeriods };
  })();

  const focusRows = displaySeries.map((item) => {
    const value = item.values[active] ?? 0;
    const pct = pctOfBaseline(value, consumptionBaseline[active] ?? null);
    const prev = active > 0 ? item.values[active - 1] : undefined;
    const wow = wowPct(value, prev);
    const delta = active > 0 ? value - (prev ?? 0) : null;
    const encoded = item.encoded[active];
    return { key: item.key, value, pct, wow, delta, encoded };
  });

  const primaryAlert = ((): { kind: AlertKind; text: string } | null => {
    if (activeAlerts.includes("spike")) {
      const wow = wowPct(consumedValues[active] ?? 0, active > 0 ? consumedValues[active - 1] : undefined);
      const consumedPctNow = pctOfBaseline(consumedValues[active] ?? 0, consumptionBaseline[active] ?? null);
      return {
        kind: "spike",
        text: copy.chartAlertSpike.replace(
          "{wow}",
          wow != null ? formatPct(wow, 0) : consumedPctNow != null ? formatPct(consumedPctNow, 0) : `>${SPIKE_PCT}%`,
        ),
      };
    }
    if (activeAlerts.includes("overdue")) {
      return {
        kind: "overdue",
        text: copy.chartAlertOverdue.replace("{days}", String(replenishMeta?.overdueDays ?? 0)),
      };
    }
    if (activeAlerts.includes("under")) {
      const wow = wowPct(consumedValues[active] ?? 0, active > 0 ? consumedValues[active - 1] : undefined);
      return {
        kind: "under",
        text: copy.chartAlertUnder.replace("{wow}", wow != null ? formatPct(wow, 0) : UNDER_WOW + "%"),
      };
    }
    if (activeAlerts.includes("low_replenish")) {
      return { kind: "low_replenish", text: copy.chartAlertLowReplenish };
    }
    return null;
  })();

  const purchaseStamp =
    purchaseDays.length === 0
      ? ""
      : purchaseDays.length === 1
        ? ` · ${copy.chartPurchaseDate.replace("{date}", purchaseDays[0]!)}`
        : ` · ${copy.chartPurchaseCount.replace("{count}", String(new Set(purchaseDays).size))}`;

  const grainLabel =
    granularity === "week" ? copy.windowWeeks : granularity === "day" ? copy.windowDays : copy.windowMonths;

  const popWord =
    granularity === "month" ? copy.chartPopMonth : granularity === "week" ? copy.chartPopWeek : copy.chartPopDay;

  const noteTemplate = String(copy[scaleNoteKey(scaleMode)] ?? copy.chartBalanceNote);
  const scaleNote = noteTemplate.replace(/\{uom\}/g, row.quantity_uom).replace(/\{pop\}/g, popWord);

  const bandTop = yAt(-BAND_INNER);
  const bandBottom = yAt(-BAND_OUTER);
  const bandY = Math.min(bandTop, bandBottom);
  const bandH = Math.abs(bandBottom - bandTop);

  function renderBar(
    key: MetricKey,
    index: number,
    peerIndex: number,
    peerCount: number,
    opts: { spike: boolean; under: boolean; lowRep: boolean; inBand: boolean; isActive: boolean },
  ) {
    const item = displaySeries.find((s) => s.key === key);
    const plot = item?.plots[index] ?? null;
    const value = item?.values[index] ?? 0;
    const box = barBox(index, key, peerIndex, peerCount);
    const emptyPolarity = isPolarityMode(scaleMode) && value <= 0;
    const emptyDelta = !isPolarityMode(scaleMode) && plot == null;

    if (emptyPolarity || emptyDelta || plot == null || plot === 0) {
  return (
        <rect
          key={key}
          className="vp-balance-history__bar"
          data-series={key}
          data-empty="true"
          x={box.x}
          y={yZero - (plot != null && plot < 0 ? 0 : 1)}
          width={box.width}
          height={1.5}
          fill="var(--line)"
          opacity={0.3}
          pointerEvents="none"
        />
      );
    }

    const limit = plot > 0 ? maxUp : maxDown;
    const overflow = Math.abs(plot) > limit + 0.01;
    const yTip = yAt(plot);
    const yRect = Math.min(yZero, yTip);
    const height = Math.max(Math.abs(yTip - yZero), 2);
    const fill =
      opts.spike && key === "consumed"
        ? ALERT_CRIMSON
        : SERIES[key].hatch && (opts.isActive || !dense)
          ? `url(#${hatchId}-ordered)`
          : SERIES[key].fill;
    const muted =
      scaleMode === "baseline_pct"
        ? key === "consumed"
          ? opts.inBand && !opts.isActive
          : !opts.lowRep && !opts.isActive && !(alertsByIndex[index] ?? []).includes("overdue")
        : !opts.isActive && !opts.spike && !opts.under && !opts.lowRep;
    const opacity = opts.isActive
      ? 1
      : muted
        ? scaleMode === "baseline_pct" && key === "consumed" && opts.inBand
          ? 0.38
          : 0.4
        : opts.spike || opts.under
          ? 0.92
          : 0.72;

    return (
      <g key={key}>
        <rect
          className="vp-balance-history__bar"
          data-series={key}
          data-alert={
            opts.spike && key === "consumed"
              ? "spike"
              : opts.under && key === "consumed"
                ? "under"
                : opts.lowRep
                  ? "low_replenish"
                  : undefined
          }
          x={box.x}
          y={yRect}
          width={box.width}
          height={height}
          rx={box.width > 3.5 ? 1 : 0}
          fill={fill}
          opacity={opacity}
          stroke={
            opts.under && key === "consumed"
              ? ALERT_AMBER
              : opts.lowRep
                ? ALERT_AMBER
                : opts.isActive
                  ? "var(--ink)"
                  : "none"
          }
          strokeWidth={opts.under || opts.lowRep ? 1.6 : opts.isActive ? 1.25 : 0}
          pointerEvents="none"
        />
        {opts.spike && key === "consumed" ? (
          <polygon
            className="vp-balance-history__spike-tip"
            points={`${xCenter(index)},${yTip - (plot < 0 ? -5 : 5)} ${xCenter(index) - 4},${yTip + (plot < 0 ? -1 : 1)} ${xCenter(index) + 4},${yTip + (plot < 0 ? -1 : 1)}`}
            fill={ALERT_CRIMSON}
            pointerEvents="none"
          />
        ) : null}
        {opts.under && key === "consumed" ? (
          <polygon
            className="vp-balance-history__under-mark"
            points={
              plot < 0
                ? `${xCenter(index)},${yTip + 6} ${xCenter(index) - 4},${yTip} ${xCenter(index) + 4},${yTip}`
                : `${xCenter(index)},${yTip - 6} ${xCenter(index) - 4},${yTip} ${xCenter(index) + 4},${yTip}`
            }
            fill={ALERT_AMBER}
            pointerEvents="none"
          />
        ) : null}
        {overflow ? (
          <polygon
            className="vp-balance-history__overflow"
            points={
              plot > 0
                ? `${xCenter(index)},${yTip - 5} ${xCenter(index) - 3.5},${yTip + 1} ${xCenter(index) + 3.5},${yTip + 1}`
                : `${xCenter(index)},${yTip + 5} ${xCenter(index) - 3.5},${yTip - 1} ${xCenter(index) + 3.5},${yTip - 1}`
            }
            fill={SERIES[key].fill}
            opacity="0.95"
            pointerEvents="none"
          />
        ) : null}
      </g>
    );
  }

  return (
    <figure
      className="vp-panel vp-balance-history space-y-3"
      data-chart="divergent"
      data-scale={scaleMode}
      data-layout={dense ? "nested" : "grouped"}
      data-dense={dense ? "true" : undefined}
      data-pinned={pinned ? "true" : undefined}
    >
      <figcaption className="vp-balance-history__caption space-y-1.5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <span className="text-lg font-semibold tracking-tight text-ink">{copy.chartBalanceTitle}</span>
          <span className="inline-flex flex-wrap items-center gap-2 text-xs font-medium text-teal-deep">
            <span className="rounded-sm border border-teal/40 bg-teal-soft/50 px-1.5 py-0.5 tabular-nums">
              {axis.length} · {grainLabel}
            </span>
            <span className="text-ink-muted font-normal">
          {copy.chartCaption
            .replace("{product}", `${row.item_code} · ${row.item_name}`)
            .replace("{site}", row.site_code)}
              {purchaseStamp}
        </span>
          </span>
        </div>

        <div className="vp-balance-history__scales" role="radiogroup" aria-label={copy.chartScaleLabel}>
          {SCALE_MODES.filter((mode) => allowedScales.includes(mode)).map((mode) => {
            const selected = scaleMode === mode;
            const label =
              mode === "delta" && granularity === "month"
                ? copy.chartScaleDeltaMonth
                : mode === "delta_pct" && granularity === "month"
                  ? copy.chartScaleDeltaPctMonth
                  : String(copy[scaleLabelKey(mode)]);
            return (
              <button
                key={mode}
                type="button"
                role="radio"
                aria-checked={selected}
                className="vp-balance-history__scale"
                data-active={selected ? "true" : undefined}
                onClick={() => setScaleMode(mode)}
              >
                {label}
              </button>
            );
          })}
        </div>

        <div className="vp-balance-history__view-tools flex flex-wrap items-center gap-2">
          <div className="vp-balance-history__zoom" role="group" aria-label={copy.chartZoomLabel}>
            <button
              type="button"
              className="vp-balance-history__zoom-btn"
              aria-label={copy.chartZoomOut}
              disabled={zoom <= 1}
              onClick={() => bumpZoom(-1)}
            >
              −
            </button>
            <button
              type="button"
              className="vp-balance-history__zoom-btn"
              data-active={zoom > 1 ? "true" : undefined}
              aria-label={copy.chartZoomReset}
              onClick={() => setZoom(1)}
            >
              {zoom <= 1 ? copy.chartZoomFit : copy.chartZoomLevel.replace("{n}", String(zoom))}
            </button>
            <button
              type="button"
              className="vp-balance-history__zoom-btn"
              aria-label={copy.chartZoomIn}
              disabled={zoom >= ZOOM_MAX || viewCount <= 12}
              onClick={() => bumpZoom(1)}
            >
              +
            </button>
          </div>
          {zoom > 1 ? (
            <span className="text-xs text-ink-muted tabular-nums">
              {copy.chartZoomWindow
                .replace("{from}", periodLabel(axis[viewStart] ?? "", granularity, locale))
                .replace("{to}", periodLabel(axis[Math.max(viewEnd - 1, viewStart)] ?? "", granularity, locale))
                .replace("{shown}", String(viewLen))
                .replace("{total}", String(axis.length))}
            </span>
          ) : null}
        </div>

        <p className="text-xs text-ink-muted text-pretty m-0 max-w-[72ch]">{scaleNote}</p>
      </figcaption>

      <div
        className="vp-balance-history__plot relative"
        data-zoomed={zoom > 1 ? "true" : undefined}
        data-pan-edge={edgeBias !== "none" ? edgeBias : undefined}
        data-pan-dir={panDir ?? undefined}
        data-panning={panDir ? "true" : undefined}
        style={{ ["--bh-plot-h" as string]: `${plotH}px` }}
      >
        <svg
          ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
          className="vp-balance-history__svg w-full h-auto touch-none"
        role="img"
          tabIndex={0}
        aria-label={`${copy.chartAria
          .replace("{product}", row.item_code)
          .replace("{site}", row.site_code)
            .replace("{count}", String(axis.length))} · ${String(copy[scaleLabelKey(scaleMode)])}${
            zoom > 1 ? ` · ${copy.chartZoomLevel.replace("{n}", String(zoom))}` : ""
          }${primaryAlert ? `. ${primaryAlert.text}` : ""}`}
          onWheel={(event) => {
            if (!event.ctrlKey && !event.metaKey) return;
            event.preventDefault();
            bumpZoom(event.deltaY < 0 ? 1 : -1);
          }}
          onMouseMove={(event) => scrub(event.clientX, event.currentTarget)}
          onMouseLeave={() => {
            if (!pinned) setHover(null);
          }}
          onClick={(event) => {
            // Ignore the synthetic click that follows touchend (would re-pin immediately).
            if (touchPinRef.current) {
              touchPinRef.current = false;
              return;
            }
            togglePinAt(event.clientX, event.currentTarget);
          }}
          onTouchStart={(event) => {
            const touch = event.touches[0];
            if (!touch || !svgRef.current) return;
            if (!pinned) scrub(touch.clientX, svgRef.current);
          }}
          onTouchMove={(event) => {
            const touch = event.touches[0];
            if (!touch || !svgRef.current) return;
            if (!pinned) scrub(touch.clientX, svgRef.current);
          }}
          onTouchEnd={(event) => {
            const touch = event.changedTouches[0];
            if (!touch || !svgRef.current) return;
            touchPinRef.current = true;
            togglePinAt(touch.clientX, svgRef.current);
          }}
          onKeyDown={(event) => {
            if (axis.length === 0) return;
            if (event.key === "ArrowRight") {
              event.preventDefault();
              const next = Math.min((hover ?? active) + 1, latest);
              pinAt(next);
            }
            if (event.key === "ArrowLeft") {
              event.preventDefault();
              const next = Math.max((hover ?? active) - 1, 0);
              pinAt(next);
            }
            if (event.key === "Home") {
              event.preventDefault();
              pinAt(0);
            }
            if (event.key === "End") {
              event.preventDefault();
              pinAt(latest);
            }
            if (event.key === "+" || event.key === "=") {
              event.preventDefault();
              bumpZoom(1);
            }
            if (event.key === "-" || event.key === "_") {
              event.preventDefault();
              bumpZoom(-1);
            }
            if (event.key === "0" && (event.ctrlKey || event.metaKey)) {
              event.preventDefault();
              setZoom(1);
            }
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              if (pinned && (pinIndex ?? active) === active) {
                releasePin(active);
              } else {
                pinAt(active);
              }
            }
            if (event.key === "Escape") {
              event.preventDefault();
              if (zoom > 1) {
                setZoom(1);
                return;
              }
              releasePin(null);
            }
          }}
        >
          <defs>
            <pattern
              id={`${hatchId}-ordered`}
              width="4"
              height="4"
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <rect width="4" height="4" fill="var(--teal-deep)" />
              <line x1="0" y1="0" x2="0" y2="4" stroke="var(--surface-raised)" strokeWidth="1.25" strokeOpacity="0.35" />
            </pattern>
            <linearGradient id={`${hatchId}-wash`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor="var(--teal)" stopOpacity="0.16" />
              <stop offset="48%" stopColor="var(--teal)" stopOpacity="0.03" />
              <stop offset="100%" stopColor="var(--chart-hot)" stopOpacity="0.1" />
            </linearGradient>
            <linearGradient id={`${hatchId}-supply`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor="var(--teal-soft)" stopOpacity="0.55" />
              <stop offset="100%" stopColor="var(--teal-soft)" stopOpacity="0" />
            </linearGradient>
            <linearGradient id={`${hatchId}-burn`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor="var(--block-soft)" stopOpacity="0" />
              <stop offset="100%" stopColor="var(--block-soft)" stopOpacity="0.55" />
            </linearGradient>
            <clipPath id={`${hatchId}-pan-clip`}>
              <rect x={PAD.l} y={PAD.t - 4} width={innerW} height={innerH + PAD.b} />
            </clipPath>
          </defs>

          {/* Hemisphere atmosphere: cool supply above zero, warm burn below. */}
          {showSupplyHemi ? (
            <rect
              className="vp-balance-history__hemi vp-balance-history__hemi--supply"
              x={PAD.l}
              y={PAD.t}
              width={innerW}
              height={Math.max(yZero - PAD.t, 0)}
              fill={`url(#${hatchId}-supply)`}
              pointerEvents="none"
            />
          ) : null}
          {showBurnHemi ? (
            <rect
              className="vp-balance-history__hemi vp-balance-history__hemi--burn"
              x={PAD.l}
              y={yZero}
              width={innerW}
              height={Math.max(PAD.t + innerH - yZero, 0)}
              fill={`url(#${hatchId}-burn)`}
              pointerEvents="none"
            />
          ) : null}

          {showBand ? (
            <rect
              className="vp-balance-history__normal-band"
              x={PAD.l}
              y={bandY}
              width={innerW}
              height={bandH}
              fill="var(--ok-soft)"
              opacity="0.55"
              pointerEvents="none"
            />
          ) : null}

          {yTicks.map((tick) => (
            <g key={tick} pointerEvents="none">
            <line
              x1={PAD.l}
              x2={W - PAD.r}
              y1={yAt(tick)}
              y2={yAt(tick)}
                className={tick === 0 ? "vp-balance-history__zero" : undefined}
                stroke={tick === 0 ? "var(--teal-deep)" : "var(--line)"}
                strokeWidth={tick === 0 ? 1.5 : 1}
                strokeDasharray={scaleMode === "baseline_pct" && tick === -100 ? "3 3" : undefined}
                strokeOpacity={tick === 0 ? 0.9 : tick === -100 ? 0.95 : 0.65}
            />
            <text
              x={PAD.l - 8}
              y={yAt(tick) + 4}
              textAnchor="end"
                fill={tick === 0 ? "var(--teal-deep)" : "var(--ink-muted)"}
                fontSize="10"
                fontWeight={tick === 0 ? 650 : 400}
            >
                {formatTick(tick)}
            </text>
          </g>
        ))}

          {/* Scrub-driven window: FLIP pan so hover toward an edge feels like the chart following. */}
          <g
            className="vp-balance-history__pan"
            data-settling={panSettling ? "true" : undefined}
            clipPath={`url(#${hatchId}-pan-clip)`}
            style={{
              transform: `translate(${panShiftPct}%, 0)`,
              ["--bh-zero" as string]: `${yZero}px`,
            }}
          >
            {/* Period seams: micro ticks every slot; month/year/quarter as taller guides. */}
            <g className="vp-balance-history__seams" pointerEvents="none" aria-hidden="true">
              {axis.map((start, index) => {
                if (index === 0 || !inView(index)) return null;
                const prev = axis[index - 1]!;
                const seam = periodSeam(start, prev, granularity);
                const x = PAD.l + slot * (index - viewStart);
                if (seam === "slot") {
                  // Dense windows: only a quiet tick on the zero line so 100+ weeks stay calm.
                  const tick = dense ? 3.5 : Math.min(upH, downH);
                  if (dense) {
                    return (
          <line
                        key={`seam-${start}`}
                        className="vp-balance-history__seam"
                        data-seam="slot"
                        x1={x}
                        x2={x}
                        y1={yZero - tick}
                        y2={yZero + tick}
                        stroke="var(--line-strong)"
                        strokeWidth="1"
                        strokeOpacity="0.28"
                      />
                    );
                  }
                  return (
                    <line
                      key={`seam-${start}`}
                      className="vp-balance-history__seam"
                      data-seam="slot"
                      x1={x}
                      x2={x}
            y1={PAD.t}
                      y2={PAD.t + innerH}
                      stroke="var(--line)"
                      strokeWidth="1"
                      strokeOpacity="0.18"
                    />
                  );
                }
                const major = seam === "year" || seam === "month";
                return (
                <line
                    key={`seam-${start}`}
                    className="vp-balance-history__seam"
                    data-seam={seam}
                    x1={x}
                    x2={x}
                    y1={PAD.t}
                    y2={PAD.t + innerH}
                    stroke={major ? "var(--teal-deep)" : "var(--line-strong)"}
                    strokeWidth={seam === "year" ? 1.25 : 1}
                    strokeOpacity={seam === "year" ? 0.38 : seam === "month" ? 0.28 : 0.22}
                    strokeDasharray={seam === "quarter" ? "2 3" : undefined}
                  />
                );
              })}
            </g>

            {overdueGaps.map((overdue, index) => {
              if (!overdue || !inView(index)) return null;
          return (
                <rect
                  key={`gap-${axis[index]}`}
                  className="vp-balance-history__overdue-gap"
                  x={xCenter(index) - clusterWidth(index) / 2}
                  y={PAD.t}
                  width={clusterWidth(index)}
                  height={innerH}
                  fill={ALERT_AMBER}
                  opacity={index === active ? 0.16 : 0.08}
                  pointerEvents="none"
                  />
                );
              })}

            {axis.length > 0 && inView(active) ? (
              <rect
                className="vp-balance-history__active-wash"
                x={xCenter(active) - clusterWidth(active) / 2 - 2}
                y={PAD.t}
                width={clusterWidth(active) + 4}
                height={innerH}
                fill={`url(#${hatchId}-wash)`}
                rx="2"
                pointerEvents="none"
              />
            ) : null}

            <g className="vp-balance-history__columns" key={`${scaleMode}-${viewLen}`} data-scale={scaleMode}>
              {axis.map((start, index) => {
                if (!inView(index)) return null;
                const isActive = index === active;
                const alerts = alertsByIndex[index] ?? [];
                const spike = alerts.includes("spike");
                const under = alerts.includes("under");
                const lowRep = alerts.includes("low_replenish");
                const consumedPct = pctOfBaseline(consumedValues[index] ?? 0, consumptionBaseline[index] ?? null);
                const inBand =
                  scaleMode === "baseline_pct" &&
                  consumedPct != null &&
                  consumedPct >= BAND_INNER &&
                  consumedPct <= BAND_OUTER &&
                  !spike &&
                  !under;
                const opts = { spike, under, lowRep, inBand, isActive };

                return (
                  <g
                    key={start}
                    className="vp-balance-history__cluster"
                    data-active={isActive ? "true" : undefined}
                    data-alert={alerts[0]}
                  >
                    {isPolarityMode(scaleMode) ? (
                      <>
                        {supplyKeys.map((key, supplyIndex) =>
                          renderBar(key, index, supplyIndex, supplyKeys.length, opts),
                        )}
                        {showConsumed ? renderBar("consumed", index, 0, 1, opts) : null}
                      </>
                    ) : (
                      metrics.map((key, peerIndex) => renderBar(key, index, peerIndex, metrics.length, opts))
                    )}
            </g>
          );
        })}
            </g>

        {axis.map((start, index) => {
              if (!inView(index)) return null;
              const viewEdgeStart = index === viewStart;
              const viewEdgeEnd = index === viewEnd - 1;
              const local = index - viewStart;
              if (local % tickStep !== 0 && !viewEdgeStart && !viewEdgeEnd && index !== active) return null;
          return (
            <text
                  key={`tick-${start}`}
                  x={
                    viewEdgeStart
                      ? Math.max(PAD.l, xCenter(index) - clusterWidth(index) / 2)
                      : viewEdgeEnd
                        ? Math.min(W - PAD.r, xCenter(index) + clusterWidth(index) / 2)
                        : xCenter(index)
                  }
                  y={H - 12}
                  textAnchor={viewEdgeStart ? "start" : viewEdgeEnd ? "end" : "middle"}
                  fill={index === active ? "var(--teal-deep)" : "var(--ink-muted)"}
              fontSize="11"
                  fontWeight={index === active || viewEdgeEnd ? 650 : 400}
                  pointerEvents="none"
            >
                  {periodLabel(start, granularity, locale)}
            </text>
          );
        })}
          </g>
      </svg>

        {zoom > 1 ? (
          <div className="vp-balance-history__pan-cues" aria-hidden="true">
            <span className="vp-balance-history__pan-edge vp-balance-history__pan-edge--start" />
            <span className="vp-balance-history__pan-edge vp-balance-history__pan-edge--end" />
            <span className="vp-balance-history__pan-sheen" />
          </div>
        ) : null}

        <div
          className="vp-balance-history__resize"
          role="separator"
          aria-orientation="horizontal"
          aria-label={copy.chartResizeHandle}
          aria-valuemin={H_MIN}
          aria-valuemax={H_MAX}
          aria-valuenow={plotH}
          tabIndex={0}
          onPointerDown={onResizePointerDown}
          onPointerMove={onResizePointerMove}
          onPointerUp={onResizePointerUp}
          onPointerCancel={onResizePointerUp}
          onDoubleClick={() => setPlotH(H_DEFAULT)}
          onKeyDown={(event) => {
            if (event.key === "ArrowUp") {
              event.preventDefault();
              setPlotH((h) => Math.max(H_MIN, h - 24));
            } else if (event.key === "ArrowDown") {
              event.preventDefault();
              setPlotH((h) => Math.min(H_MAX, h + 24));
            } else if (event.key === "Home") {
              event.preventDefault();
              setPlotH(H_DEFAULT);
            }
          }}
        >
          <span className="vp-balance-history__resize-grip" aria-hidden="true" />
        </div>

        {axis.length > 0 ? (
          <div
            className="vp-chart-tooltip"
            role="tooltip"
            style={{
              left: `${Math.min(90, Math.max(10, (xCenter(active) / W) * 100))}%`,
            }}
          >
            <p className="vp-chart-tooltip__period">
              {axisTick(axis[active] ?? row.period_start, active, axis, purchaseDays, granularity, locale)}
              {active === latest ? ` · ${copy.chartCurrent}` : ""}
              {pinned ? " · ⊙" : ""}
              {` · ${String(copy[scaleLabelKey(scaleMode)])}`}
            </p>
            <ul className="vp-chart-tooltip__metrics">
              {focusRows.map((item) => (
                <li key={item.key} data-series={item.key}>
                  <span className="vp-chart-tooltip__swatch" style={{ background: SERIES[item.key].fill }} />
                  <span className="vp-chart-tooltip__name">{labels[item.key]}</span>
                  <span className="vp-chart-tooltip__value tabular-nums">
                    {formatQty(item.value)} {row.quantity_uom}
                    {item.pct != null ? ` · ${copy.chartPctOfAvg.replace("{pct}", formatPct(item.pct, 0))}` : ""}
                    {item.delta != null
                      ? ` · ${copy.chartDeltaAbs
                          .replace("{delta}", formatQty(item.delta))
                          .replace("{uom}", row.quantity_uom)}`
                      : ""}
                    {item.wow != null ? ` · ${(granularity === "month" ? copy.chartMom : copy.chartWow).replace("{wow}", formatPct(item.wow, 0))}` : ""}
                  </span>
                </li>
              ))}
            </ul>
            {replenishMeta ? (
              <p className="vp-chart-tooltip__delta">
                {copy.chartReplenishTiming
                  .replace("{days}", String(replenishMeta.elapsedDays))
                  .replace("{expected}", String(replenishMeta.expectedDays))}
                {replenishMeta.overdueDays > 0
                  ? copy.chartReplenishOverdue.replace("{days}", String(replenishMeta.overdueDays))
                  : ""}
              </p>
            ) : null}
            {primaryAlert ? (
              <p className="vp-chart-tooltip__alert" data-kind={primaryAlert.kind}>
                {primaryAlert.text}
              </p>
            ) : null}
          </div>
        ) : null}
      </div>

      <div className="vp-chart-readout vp-balance-history__readout" role="status" aria-live="polite">
        <span className="vp-chart-readout__period">
          {axisTick(axis[active] ?? row.period_start, active, axis, purchaseDays, granularity, locale)}
          {active === latest ? ` · ${copy.chartCurrent}` : ""}
        </span>
        <span className="vp-balance-history__chips">
          {focusRows.map((item) => (
            <span key={item.key} className="vp-balance-history__chip" data-series={item.key}>
              <span className="vp-balance-history__chip-swatch" style={{ background: SERIES[item.key].fill }} />
              <span className="font-medium">{labels[item.key]}</span>
              <span className="tabular-nums">
                {formatQty(item.value)}
                {item.pct != null ? ` · ${formatPct(item.pct, 0)}` : ""}
                {item.delta != null ? ` · ${item.delta > 0 ? "+" : ""}${formatQty(item.delta)}` : ""}
                {consumptionBaseline[active] != null
                  ? ` · ${copy.baseline} ${formatQty(consumptionBaseline[active]!)}`
                  : ""}
              </span>
            </span>
          ))}
        </span>
      </div>

      <div className="vp-balance-history__legend flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        {metrics.map((key) => (
          <span key={key} className="inline-flex items-center gap-2">
            <span
              className="vp-balance-history__legend-swatch"
              data-series={key}
              data-hatch={SERIES[key].hatch ? "true" : undefined}
              style={{ background: SERIES[key].fill }}
              aria-hidden
            />
            <span>
              {labels[key]}
              {isPolarityMode(scaleMode) ? (key === "consumed" ? " (−)" : " (+)") : ""}
            </span>
          </span>
        ))}
        {showBand ? (
        <span className="inline-flex items-center gap-2 text-ink-muted" title={copy.windowBandHelp}>
            <svg width="16" height="10" aria-hidden="true">
              <rect x="0" y="1" width="16" height="8" fill="var(--teal-soft)" opacity="0.7" />
              <line x1="1" x2="15" y1="5" y2="5" stroke="var(--teal-deep)" strokeWidth="1.5" strokeDasharray="2 2" />
          </svg>
          <span>
              {copy.chartNormalBand}
            {lookback > 0 ? ` · ${lookback}` : ""}
          </span>
        </span>
        ) : null}
        <span className="text-xs text-ink-muted">{copy.chartHoverHint}</span>
      </div>
    </figure>
  );
}
