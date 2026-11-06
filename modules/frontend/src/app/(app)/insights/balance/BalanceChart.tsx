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

type Props = {
  row: TrackingRow;
  metrics: readonly MetricKey[];
  granularity: ChartUnit;
  lookback: number;
  labels: Record<MetricKey, string>;
  copy: MessageCatalog["tracking"];
};

/** Ledger strip: ordered, received, and consumed quantities across the window. */
export function BalanceChart({ row, metrics, granularity, lookback, labels, copy }: Props) {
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

  const active = hover == null ? Math.max(axis.length - 1, 0) : Math.min(hover, axis.length - 1);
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

  return (
    <figure className="vp-panel space-y-3">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-semibold tracking-tight">{copy.chartTitle}</span>
        <span className="text-sm text-ink-muted">
          {copy.chartCaption
            .replace("{product}", `${row.item_code} · ${row.item_name}`)
            .replace("{site}", row.site_code)}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-auto"
        role="img"
        aria-label={copy.chartAria
          .replace("{product}", row.item_code)
          .replace("{site}", row.site_code)
          .replace("{count}", String(axis.length))}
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
        {axis.length > 0 ? (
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
              x={xAt(index)}
              y={H - 10}
              textAnchor="middle"
              fill={index === axis.length - 1 ? "var(--ink)" : "var(--ink-muted)"}
              fontSize="11"
              fontWeight={index === axis.length - 1 ? 600 : 400}
            >
              {periodLabel(start, granularity, locale)}
            </text>
          );
        })}
      </svg>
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
        <span className="ml-auto tabular-nums text-ink-muted">
          {periodLabel(axis[active] ?? row.period_start, granularity, locale)}
          {active === axis.length - 1 ? ` · ${copy.chartCurrent}` : ""}
          {activeBands
            .map((item) => {
              const qty = ` · ${labels[item.key]} ${formatQty(item.value)}`;
              if (item.baseline == null) return qty;
              return `${qty} (avg ${formatQty(item.baseline)})`;
            })
            .join("")}
          {` ${row.quantity_uom}`}
        </span>
      </div>
    </figure>
  );
}
