"use client";

import { useMemo, useState } from "react";

import { useLocale } from "@/i18n/LocaleProvider";
import type { MessageCatalog } from "@/i18n/messages/en_US";
import type { ChartMetricBand, ChartUnit, TrackingRow } from "@/lib/types";

type MetricKey = "ordered" | "received" | "consumed";

// Hues sit far apart on the wheel and the dash pattern keeps series apart without color.
const SERIES: Record<MetricKey, { stroke: string; dash?: string }> = {
  ordered: { stroke: "#2c5d9e", dash: "7 4" },
  received: { stroke: "#c8860d" },
  consumed: { stroke: "#a3322a" },
};

const W = 640;
const H = 248;
const PAD = { l: 46, r: 16, t: 16, b: 36 };

type Point = {
  start: string;
  quantity: number;
  isCurrent: boolean;
  band: { baseline: number | null; lower: number | null; upper: number | null };
};

function formatQty(value: number): string {
  return value.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function numOrNull(value: string | null | undefined): number | null {
  if (value == null || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function bandOf(pointBand: ChartMetricBand | undefined, fallback?: {
  baseline: string | null;
  lower: string | null;
  upper: string | null;
}): Point["band"] {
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

function datesInPeriod(start: string, index: number, axis: string[], days: readonly string[], granularity: ChartUnit): string[] {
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

function areaPath(
  lowers: Array<number | null>,
  uppers: Array<number | null>,
  xAt: (index: number) => number,
  yAt: (value: number) => number,
): string | null {
  const segments: string[] = [];
  let run: number[] = [];
  const flush = () => {
    if (run.length === 0) return;
    const top = run
      .map((index) => `${index === run[0] ? "M" : "L"} ${xAt(index)} ${yAt(uppers[index] as number)}`)
      .join(" ");
    const bottom = [...run]
      .reverse()
      .map((index, offset) => `${offset === 0 ? "L" : "L"} ${xAt(index)} ${yAt(lowers[index] as number)}`)
      .join(" ");
    segments.push(`${top} ${bottom} Z`);
    run = [];
  };
  for (let index = 0; index < lowers.length; index += 1) {
    if (lowers[index] == null || uppers[index] == null) {
      flush();
      continue;
    }
    run.push(index);
  }
  flush();
  return segments.length > 0 ? segments.join(" ") : null;
}

export type UnitPrice = { currency: string; perUnit: number };

type Props = {
  row: TrackingRow;
  metrics: readonly MetricKey[];
  granularity: ChartUnit;
  lookback: number;
  labels: Record<MetricKey, string>;
  copy: MessageCatalog["tracking"];
  /** Committed spend divided by ordered quantity for this product. */
  unitPrice?: UnitPrice | null;
  /** Supplier invoice dates for this product at this site. */
  purchaseDays?: readonly string[];
};

/** Ledger strip: ordered, received, and consumed quantities across the window. */
export function BalanceChart({
  row,
  metrics,
  granularity,
  lookback,
  labels,
  copy,
  unitPrice = null,
  purchaseDays = [],
}: Props) {
  const { locale } = useLocale();
  const [hover, setHover] = useState<number | null>(null);

  const axis = useMemo(() => {
    const starts = new Set<string>();
    for (const key of metrics) {
      for (const point of pointsFor(row, key)) starts.add(point.start);
    }
    return [...starts].sort();
  }, [row, metrics]);

  const series = useMemo(() => {
    return metrics.map((key) => {
      const byStart = new Map(pointsFor(row, key).map((point) => [point.start, point]));
      return {
        key,
        values: axis.map((start) => byStart.get(start)?.quantity ?? 0),
        baselines: axis.map((start) => byStart.get(start)?.band.baseline ?? null),
        lowers: axis.map((start) => byStart.get(start)?.band.lower ?? null),
        uppers: axis.map((start) => byStart.get(start)?.band.upper ?? null),
      };
    });
  }, [axis, metrics, row]);

  const showZone = metrics.length === 1;
  const zone = showZone ? series[0] : null;

  const maxValue = Math.max(
    1,
    ...series.flatMap((item) => item.values),
    ...series.flatMap((item) => item.uppers.map((value) => value ?? 0)),
  );
  const innerW = W - PAD.l - PAD.r;
  const innerH = H - PAD.t - PAD.b;
  const xAt = (index: number) =>
    PAD.l + (axis.length <= 1 ? innerW / 2 : (index / (axis.length - 1)) * innerW);
  const yAt = (value: number) => PAD.t + innerH - (value / maxValue) * innerH;

  const peak = (() => {
    let best = Math.max(axis.length - 1, 0);
    let bestDelta = Number.NEGATIVE_INFINITY;
    const ordered = series.find((item) => item.key === "ordered");
    const consumed = series.find((item) => item.key === "consumed");
    for (let index = 0; index < axis.length; index += 1) {
      const orderedQty = ordered?.values[index] ?? 0;
      const consumedQty = consumed?.values[index] ?? 0;
      const delta = ordered ? orderedQty - consumedQty : series[0]?.values[index] ?? 0;
      if (delta > bestDelta) {
        bestDelta = delta;
        best = index;
      }
    }
    return best;
  })();
  const active = hover == null ? peak : Math.min(hover, Math.max(axis.length - 1, 0));
  const ticks = [0, 0.5, 1].map((fraction) => maxValue * fraction);
  const zonePath = zone ? areaPath(zone.lowers, zone.uppers, xAt, yAt) : null;

  function nearestIndex(clientX: number, svg: SVGSVGElement) {
    const rect = svg.getBoundingClientRect();
    const svgX = ((clientX - rect.left) / rect.width) * W;
    let nearest = 0;
    let best = Number.POSITIVE_INFINITY;
    for (let index = 0; index < axis.length; index += 1) {
      const distance = Math.abs(xAt(index) - svgX);
      if (distance < best) {
        best = distance;
        nearest = index;
      }
    }
    return nearest;
  }

  const activeBands = series.map((item) => ({
    key: item.key,
    baseline: item.baselines[active],
    lower: item.lowers[active],
    upper: item.uppers[active],
    value: item.values[active] ?? 0,
  }));

  const valueAt = (key: MetricKey, index: number): number | null => {
    const item = series.find((entry) => entry.key === key);
    return item ? item.values[index] ?? 0 : null;
  };
  const orderedNow = valueAt("ordered", active);
  const consumedNow = valueAt("consumed", active);
  const unitIncrease = (() => {
    if (orderedNow != null && consumedNow != null) return orderedNow - consumedNow;
    const shown = series[0];
    if (!shown) return 0;
    const previous = active > 0 ? shown.values[active - 1] : 0;
    return shown.values[active] - previous;
  })();
  const moneyIncrease =
    unitPrice && unitIncrease > 0 ? unitIncrease * unitPrice.perUnit : null;
  const moneyLabel =
    moneyIncrease == null
      ? null
      : new Intl.NumberFormat(locale === "es_LATAM" ? "es-CO" : "en-US", {
          style: "currency",
          currency: unitPrice!.currency,
          maximumFractionDigits: 0,
        })
          .format(moneyIncrease)
          .replaceAll(" ", "\u00a0");
  const increaseLabel =
    unitIncrease > 0.0001
      ? copy.chartIncrease.replace("{qty}", formatQty(unitIncrease)).replace("{uom}", row.quantity_uom)
      : null;
  const yOrdered = orderedNow == null ? null : yAt(orderedNow);
  const yConsumed = consumedNow == null ? null : yAt(consumedNow);
  const bracketTop = yOrdered != null && yConsumed != null ? Math.min(yOrdered, yConsumed) : null;
  const bracketBottom = yOrdered != null && yConsumed != null ? Math.max(yOrdered, yConsumed) : null;
  const labelX = W - PAD.r;
  const labelY = PAD.t + 14;

  return (
    <figure className="vp-panel space-y-3">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-semibold tracking-tight">{copy.chartTitle}</span>
        <span className="text-sm text-ink-muted">
          {copy.chartCaption
            .replace("{product}", `${row.item_code} · ${row.item_name}`)
            .replace("{site}", row.site_code)}
          {purchaseDays.length > 0
            ? ` · ${copy.chartPurchaseDate.replace("{date}", [...new Set(purchaseDays)].sort().join(", "))}`
            : ""}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-auto"
        role="img"
        aria-label={`${copy.chartAria
          .replace("{product}", row.item_code)
          .replace("{site}", row.site_code)
          .replace("{count}", String(axis.length))}${
          increaseLabel ? `. ${increaseLabel}${moneyLabel ? `, ${copy.chartMoneyIncrease.replace("{money}", moneyLabel)}` : ""}` : ""
        }`}
        onMouseMove={(event) => setHover(nearestIndex(event.clientX, event.currentTarget))}
        onMouseLeave={() => setHover(null)}
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={PAD.l}
              x2={W - PAD.r}
              y1={yAt(tick)}
              y2={yAt(tick)}
              stroke="var(--line)"
              strokeWidth="1"
            />
            <text
              x={PAD.l - 8}
              y={yAt(tick) + 4}
              textAnchor="end"
              fill="var(--ink-muted)"
              fontSize="11"
            >
              {formatQty(tick)}
            </text>
          </g>
        ))}
        {zonePath ? (
          <path d={zonePath} fill={SERIES[zone!.key].stroke} fillOpacity="0.14" stroke="none" />
        ) : null}
        {axis.length > 0 && bracketTop == null ? (
          <line
            x1={xAt(active)}
            x2={xAt(active)}
            y1={PAD.t}
            y2={H - PAD.b}
            stroke="var(--ink)"
            strokeOpacity="0.35"
            strokeDasharray="3 3"
          />
        ) : null}
        {increaseLabel ? (
          <g>
            {bracketTop != null && bracketBottom != null ? (
              <>
                <line
                  x1={xAt(active)}
                  x2={xAt(active)}
                  y1={bracketTop}
                  y2={bracketBottom}
                  stroke="var(--warn)"
                  strokeWidth="2"
                />
                <line x1={xAt(active) - 5} x2={xAt(active) + 5} y1={bracketTop} y2={bracketTop} stroke="var(--warn)" strokeWidth="2" />
                <line x1={xAt(active) - 5} x2={xAt(active) + 5} y1={bracketBottom} y2={bracketBottom} stroke="var(--warn)" strokeWidth="2" />
              </>
            ) : null}
            <text
              x={labelX}
              y={labelY}
              textAnchor="end"
              fill="var(--warn)"
              fontSize="13"
              fontWeight="600"
            >
              {increaseLabel}
            </text>
            {moneyLabel ? (
              <text
                x={labelX}
                y={labelY + 16}
                textAnchor="end"
                fill="var(--ink)"
                fontSize="13"
                fontWeight="600"
              >
                {copy.chartMoneyIncrease.replace("{money}", moneyLabel)}
              </text>
            ) : null}
          </g>
        ) : null}
        {series.map((item) => {
          const path = item.values
            .map((value, index) => `${index === 0 ? "M" : "L"} ${xAt(index)} ${yAt(value)}`)
            .join(" ");
          const average = item.baselines
            .map((value, index) =>
              value == null ? null : `${index === 0 || item.baselines[index - 1] == null ? "M" : "L"} ${xAt(index)} ${yAt(value)}`,
            )
            .filter(Boolean)
            .join(" ");
          return (
            <g key={item.key}>
              {average ? (
                <path
                  d={average}
                  fill="none"
                  stroke={SERIES[item.key].stroke}
                  strokeWidth="1.5"
                  strokeOpacity="0.55"
                  strokeDasharray="2 3"
                  strokeLinejoin="round"
                />
              ) : null}
              <path
                d={path}
                fill="none"
                stroke={SERIES[item.key].stroke}
                strokeWidth="2.5"
                strokeDasharray={SERIES[item.key].dash}
                strokeLinejoin="round"
              />
              {item.values.map((value, index) => {
                const upper = item.uppers[index];
                const lower = item.lowers[index];
                const outside =
                  (upper != null && value > upper) || (lower != null && value < lower);
                return (
                  <circle
                    key={`${item.key}-${axis[index]}`}
                    cx={xAt(index)}
                    cy={yAt(value)}
                    r={outside ? 5 : index === axis.length - 1 ? 4.5 : 3}
                    fill={SERIES[item.key].stroke}
                    stroke={outside ? "var(--surface-raised)" : undefined}
                    strokeWidth={outside ? 2 : undefined}
                  />
                );
              })}
            </g>
          );
        })}
        {axis.map((start, index) => {
          const step = Math.ceil(axis.length / 8);
          if (index % step !== 0 && index !== axis.length - 1) return null;
          return (
            <text
              key={start}
              x={index === 0 ? xAt(index) : index === axis.length - 1 ? Math.min(xAt(index), W - PAD.r) : xAt(index)}
              y={H - 10}
              textAnchor={index === 0 ? "start" : index === axis.length - 1 ? "end" : "middle"}
              fill={index === axis.length - 1 ? "var(--ink)" : "var(--ink-muted)"}
              fontSize="11"
              fontWeight={index === axis.length - 1 ? 600 : 400}
            >
              <title>{datesInPeriod(start, index, axis, purchaseDays, granularity).join(", ")}</title>
              {axisTick(start, index, axis, purchaseDays, granularity, locale)}
            </text>
          );
        })}
      </svg>
      <div className="vp-chart-readout" role="status" aria-live="polite">
        <span className="vp-chart-readout__period">
          {axisTick(axis[active] ?? row.period_start, active, axis, purchaseDays, granularity, locale)}
          {active === axis.length - 1 ? ` · ${copy.chartCurrent}` : ""}
        </span>
        <span className="vp-chart-readout__metrics">
          {activeBands
            .map((item) => {
              const qty = `${labels[item.key]} ${formatQty(item.value)}`;
              if (item.baseline == null) return qty;
              return `${qty} (avg ${formatQty(item.baseline)})`;
            })
            .join(" · ")}
          {` ${row.quantity_uom}`}
          {increaseLabel ? ` · ${increaseLabel}` : ""}
          {moneyLabel ? ` · ${copy.chartMoneyIncrease.replace("{money}", moneyLabel)}` : ""}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        {metrics.map((key) => (
          <span key={key} className="inline-flex items-center gap-2">
            <svg width="22" height="6" aria-hidden="true">
              <line
                x1="1"
                x2="21"
                y1="3"
                y2="3"
                stroke={SERIES[key].stroke}
                strokeWidth="2.5"
                strokeDasharray={SERIES[key].dash ? "5 3" : undefined}
              />
            </svg>
            <span>{labels[key]}</span>
          </span>
        ))}
        <span className="inline-flex items-center gap-2 text-ink-muted" title={copy.windowBandHelp}>
          <svg width="22" height="6" aria-hidden="true">
            <line
              x1="1"
              x2="21"
              y1="3"
              y2="3"
              stroke="var(--ink-muted)"
              strokeWidth="1.5"
              strokeDasharray="2 3"
            />
          </svg>
          <span>
            {copy.windowBand}
            {lookback > 0 ? ` · ${lookback}` : ""}
          </span>
        </span>
      </div>
    </figure>
  );
}
