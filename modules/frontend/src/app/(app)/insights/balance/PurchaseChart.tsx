"use client";

import { useEffect, useMemo, useState } from "react";

import { useLocale } from "@/i18n/LocaleProvider";
import type { MessageCatalog } from "@/i18n/messages/en_US";
import type { ChartUnit, TrackingToleranceMode } from "@/lib/types";

export type PurchaseLine = {
  itemId: string;
  siteId: string;
  day: string;
  qty: number;
  uom: string;
  unitCost: number;
  currency: string;
};

type NamedLine = PurchaseLine & { code: string; name: string; amount: number };

const W = 640;
const H = 236;
const PAD = { l: 52, r: 16, t: 22, b: 36 };

function axisMoney(amount: number, currency: string, locale: string): string {
  return new Intl.NumberFormat(locale === "es_LATAM" ? "es-CO" : "en-US", {
    style: "currency",
    currency,
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(amount);
}

function money(amount: number, currency: string, locale: string): string {
  return new Intl.NumberFormat(locale === "es_LATAM" ? "es-CO" : "en-US", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  })
    .format(amount)
    .replaceAll(" ", "\u00a0");
}

function qty(value: number, locale: string): string {
  return new Intl.NumberFormat(locale === "es_LATAM" ? "es-CO" : "en-US", {
    maximumFractionDigits: 2,
  }).format(value);
}

export type PurchaseWindow = {
  lookback: number;
  toleranceMode: TrackingToleranceMode;
  toleranceValue: number;
};

export type PurchaseRange = { from: string; to: string };

type Band = { baseline: number; lower: number; upper: number };

function linearTrend(values: readonly number[]): number[] {
  const count = values.length;
  if (count === 0) return [];
  if (count === 1) return [values[0]];
  let sumX = 0;
  let sumY = 0;
  let sumXY = 0;
  let sumXX = 0;
  for (let index = 0; index < count; index += 1) {
    sumX += index;
    sumY += values[index];
    sumXY += index * values[index];
    sumXX += index * index;
  }
  const denom = count * sumXX - sumX * sumX;
  if (denom === 0) {
    const mean = sumY / count;
    return values.map(() => mean);
  }
  const slope = (count * sumXY - sumX * sumY) / denom;
  const intercept = (sumY - slope * sumX) / count;
  return values.map((_, index) => Math.max(0, intercept + slope * index));
}

/**
 * Moving-average band of the previous `lookback` calendar periods, the way the table computes it:
 * periods with no purchases count as zero, and periods before the first purchase are not counted.
 * A column has a band once `lookback` periods of history exist.
 */
function rollingBands(
  keys: readonly string[],
  totals: ReadonlyMap<string, number>,
  firstKey: string,
  bucket: ChartUnit,
  window: PurchaseWindow,
): Array<Band | null> {
  const { lookback, toleranceMode, toleranceValue } = window;
  if (!Number.isFinite(lookback) || lookback < 1 || !Number.isFinite(toleranceValue) || toleranceValue < 0) {
    return keys.map(() => null);
  }
  return keys.map((key) => {
    const history: number[] = [];
    for (let back = lookback; back >= 1; back -= 1) {
      const start = shiftBucketIso(key, bucket, -back);
      if (start >= firstKey) history.push(totals.get(start) ?? 0);
    }
    if (history.length < lookback) return null;
    const mean = history.reduce((sum, value) => sum + value, 0) / history.length;
    let delta = 0;
    if (toleranceMode === "percent") {
      delta = (mean * toleranceValue) / 100;
    } else if (toleranceMode === "stddev") {
      const variance = history.reduce((sum, value) => sum + (value - mean) ** 2, 0) / history.length;
      delta = toleranceValue * Math.sqrt(variance);
    } else {
      return null;
    }
    return { baseline: mean, lower: Math.max(0, mean - delta), upper: mean + delta };
  });
}

function bandArea(
  bands: ReadonlyArray<Band | null>,
  xAt: (index: number) => number,
  yAt: (value: number) => number,
): string | null {
  const segments: string[] = [];
  let run: number[] = [];
  const flush = () => {
    if (run.length === 0) return;
    const top = run
      .map((index, offset) => `${offset === 0 ? "M" : "L"} ${xAt(index)} ${yAt(bands[index]!.upper)}`)
      .join(" ");
    const bottom = [...run]
      .reverse()
      .map((index) => `L ${xAt(index)} ${yAt(bands[index]!.lower)}`)
      .join(" ");
    segments.push(`${top} ${bottom} Z`);
    run = [];
  };
  bands.forEach((band, index) => {
    if (!band) {
      flush();
      return;
    }
    run.push(index);
  });
  flush();
  return segments.length > 0 ? segments.join(" ") : null;
}

export function periodStartIso(iso: string, unit: ChartUnit): string {
  const [year, month, day] = iso.split("-").map(Number);
  if (unit === "month") return `${year}-${String(month).padStart(2, "0")}-01`;
  if (unit === "week") {
    const date = new Date(Date.UTC(year, (month || 1) - 1, day || 1));
    const weekday = date.getUTCDay();
    const mondayOffset = weekday === 0 ? 6 : weekday - 1;
    date.setUTCDate(date.getUTCDate() - mondayOffset);
    return date.toISOString().slice(0, 10);
  }
  return iso;
}

export function shiftPeriodIso(iso: string, unit: "week" | "month", offset: number): string {
  const [year, month, day] = iso.split("-").map(Number);
  if (unit === "week") {
    const date = new Date(Date.UTC(year, (month || 1) - 1, day || 1));
    date.setUTCDate(date.getUTCDate() + offset * 7);
    return date.toISOString().slice(0, 10);
  }
  const monthIndex = year * 12 + (month - 1) + offset;
  const nextYear = Math.floor(monthIndex / 12);
  const nextMonth = (monthIndex % 12) + 1;
  return `${nextYear}-${String(nextMonth).padStart(2, "0")}-01`;
}

function shiftBucketIso(iso: string, unit: ChartUnit, offset: number): string {
  if (unit !== "day") return shiftPeriodIso(iso, unit, offset);
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(year, (month || 1) - 1, day || 1));
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
}

/** Cap matches ChartWindow ``MAX_BUCKETS`` so densify cannot runaway on a bad range. */
const MAX_PERIOD_KEYS = 120;

/** Every bucket start from ``from`` through ``to`` (inclusive), aligned to ``bucket``. */
function enumeratePeriodKeys(from: string, to: string, bucket: ChartUnit): string[] {
  if (!from || !to || from > to) return [];
  const keys: string[] = [];
  let cursor = periodStartIso(from, bucket);
  const end = periodStartIso(to, bucket);
  for (let guard = 0; guard < MAX_PERIOD_KEYS && cursor <= end; guard += 1) {
    keys.push(cursor);
    cursor = shiftBucketIso(cursor, bucket, 1);
  }
  return keys;
}

function niceCeiling(value: number): number {
  if (!Number.isFinite(value) || value <= 0) return 1;
  const padded = value * 1.08;
  const magnitude = 10 ** Math.floor(Math.log10(padded));
  const fraction = padded / magnitude;
  const step = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10;
  return step * magnitude;
}

type MonthMark = { index: number; count: number; key: string; year: string; month: string };

/**
 * Runs of columns that share a calendar month (a year when every column is a month).
 * Each run starts where the month changes, so the chart can draw a divider and name it.
 */
function monthMarks(days: readonly { day: string }[], bucket: ChartUnit): MonthMark[] {
  const marks: MonthMark[] = [];
  days.forEach((column, index) => {
    const [year, month] = column.day.split("-");
    const key = bucket === "month" ? year : `${year}-${month}`;
    const last = marks[marks.length - 1];
    if (last && last.key === key) {
      last.count += 1;
      return;
    }
    marks.push({ index, count: 1, key, year, month });
  });
  return marks;
}

function monthMarkLabel(mark: MonthMark, width: number, bucket: ChartUnit, locale: string): string {
  const tag = locale === "es_LATAM" ? "es" : "en";
  const date = new Date(Date.UTC(Number(mark.year), Number(mark.month || "1") - 1, 1));
  if (bucket === "month") return width >= 28 ? mark.year : "";
  if (width >= 96) return date.toLocaleDateString(tag, { month: "long", year: "numeric", timeZone: "UTC" });
  if (width >= 56) return date.toLocaleDateString(tag, { month: "short", year: "2-digit", timeZone: "UTC" });
  if (width >= 28) return date.toLocaleDateString(tag, { month: "short", timeZone: "UTC" });
  return "";
}

function dayLabel(iso: string, bucket: ChartUnit, locale: string): string {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(year, (month || 1) - 1, day || 1));
  const tag = locale === "es_LATAM" ? "es" : "en";
  if (bucket === "month") {
    return date.toLocaleDateString(tag, { month: "short", year: "2-digit", timeZone: "UTC" });
  }
  return date.toLocaleDateString(tag, { month: "short", day: "numeric", timeZone: "UTC" });
}

/** Purchase columns for the window and bucket the user picked. */
export function PurchaseChart({
  lines,
  names,
  copy,
  window = null,
  range = null,
  bucket = "day",
  caption,
}: {
  lines: readonly PurchaseLine[];
  names: ReadonlyMap<string, { code: string; name: string }>;
  copy: MessageCatalog["tracking"];
  /** Moving-average band (same lookback/tolerance as Balance / alerts when available). */
  window?: PurchaseWindow | null;
  /** Inclusive invoice dates kept on the chart. A reversed range shows nothing. */
  range?: PurchaseRange | null;
  /** Groups invoice lines into day, week, or month columns. */
  bucket?: ChartUnit;
  /** Optional product · site label shown next to the title (matches Balance focus). */
  caption?: string;
}) {
  const { locale } = useLocale();
  const [metric, setMetric] = useState<"qty" | "amount">("qty");
  const named = useMemo<NamedLine[]>(
    () =>
      lines
        .filter((line) => line.qty > 0 && line.day)
        .map((line) => {
          const item = names.get(line.itemId);
          return {
            ...line,
            code: item?.code ?? line.itemId.slice(0, 8),
            name: item?.name ?? "",
            amount: line.qty * line.unitCost,
          };
        })
        .sort((left, right) => left.day.localeCompare(right.day) || left.code.localeCompare(right.code)),
    [lines, names],
  );
  const singleUom = useMemo(() => {
    const uoms = new Set(named.map((line) => line.uom).filter(Boolean));
    return uoms.size === 1 ? [...uoms][0]! : null;
  }, [named]);
  const activeMetric: "qty" | "amount" = singleUom ? metric : "amount";
  const days = useMemo(() => {
    const grouped = new Map<string, NamedLine[]>();
    for (const line of named) {
      const bucket = grouped.get(line.day) ?? [];
      bucket.push(line);
      grouped.set(line.day, bucket);
    }
    return [...grouped.entries()].map(([day, items]) => ({
      day,
      items,
      qty: items.reduce((sum, item) => sum + item.qty, 0),
      amount: items.reduce((sum, item) => sum + item.amount, 0),
      currency: items[0]?.currency ?? "COP",
    }));
  }, [named]);
  const visible = useMemo(() => {
    type Column = (typeof days)[number];
    const inRange =
      !range?.from || !range.to
        ? days
        : range.from > range.to
          ? []
          : days.filter((day) => day.day >= range.from && day.day <= range.to);
    const grouped = new Map<string, Column>();
    for (const column of inRange) {
      const key = periodStartIso(column.day, bucket);
      const existing = grouped.get(key);
      if (!existing) {
        grouped.set(key, { ...column, day: key, items: [...column.items] });
        continue;
      }
      existing.items.push(...column.items);
      existing.qty += column.qty;
      existing.amount += column.amount;
    }
    // Fill every bucket in the ChartWindow so Compras shares Balance’s domain
    // (zero-purchase periods count as zero, same as the table / rolling band).
    if (range?.from && range.to && range.from <= range.to) {
      const currency = inRange[0]?.currency ?? named[0]?.currency ?? "COP";
      return enumeratePeriodKeys(range.from, range.to, bucket).map((key) => {
        const existing = grouped.get(key);
        return (
          existing ?? {
            day: key,
            items: [],
            qty: 0,
            amount: 0,
            currency,
          }
        );
      });
    }
    return [...grouped.values()].sort((left, right) => left.day.localeCompare(right.day));
  }, [bucket, days, named, range]);
  const valueOf = (column: { qty: number; amount: number }) =>
    activeMetric === "qty" ? column.qty : column.amount;
  const history = useMemo(() => {
    const totals = new Map<string, number>();
    let first = "";
    for (const line of named) {
      const key = periodStartIso(line.day, bucket);
      totals.set(key, (totals.get(key) ?? 0) + (activeMetric === "qty" ? line.qty : line.amount));
      if (!first || key < first) first = key;
    }
    return { totals, first };
  }, [activeMetric, bucket, named]);
  const reference = useMemo(() => {
    const values = visible.map((day) => (activeMetric === "qty" ? day.qty : day.amount));
    return {
      trend: linearTrend(values),
      bands: window
        ? rollingBands(
            visible.map((day) => day.day),
            history.totals,
            history.first,
            bucket,
            window,
          )
        : values.map(() => null),
    };
  }, [activeMetric, bucket, history, visible, window]);
  const [hover, setHover] = useState<number | null>(null);
  // Prefer the latest purchase column so densified trailing zeros do not hide the readout.
  const defaultActive = useMemo(() => {
    for (let index = visible.length - 1; index >= 0; index -= 1) {
      if (valueOf(visible[index]!) > 0) return index;
    }
    return Math.max(visible.length - 1, 0);
  }, [activeMetric, visible]);
  useEffect(() => {
    setHover(null);
  }, [bucket, visible.length, visible[0]?.day, visible[visible.length - 1]?.day]);
  const active = Math.min(hover == null ? defaultActive : hover, Math.max(visible.length - 1, 0));
  const focus = visible[active];
  const focusBand = reference.bands[active] ?? null;
  const focusTrend = reference.trend[active] ?? null;

  const controls = singleUom ? (
    <div className="vp-balance-history__scales" role="group" aria-label={copy.chartMetricAria}>
      <button
        type="button"
        className="vp-balance-history__scale"
        data-active={activeMetric === "qty"}
        aria-pressed={activeMetric === "qty"}
        onClick={() => setMetric("qty")}
      >
        {copy.chartMetricQty.replace("{uom}", singleUom)}
      </button>
      <button
        type="button"
        className="vp-balance-history__scale"
        data-active={activeMetric === "amount"}
        aria-pressed={activeMetric === "amount"}
        onClick={() => setMetric("amount")}
      >
        {copy.chartMetricAmount}
      </button>
    </div>
  ) : null;

  if (visible.length === 0) {
    return (
      <figure className="vp-panel space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <figcaption className="space-y-1">
            <span className="block text-lg font-semibold tracking-tight text-balance text-ink">
              {copy.chartTitle}
            </span>
            {caption ? <span className="block text-sm text-ink-muted">{caption}</span> : null}
          </figcaption>
          {controls}
        </div>
        <p className="text-sm text-ink-muted">{copy.chartEmpty}</p>
      </figure>
    );
  }

  const maxAmount = Math.max(
    1,
    ...visible.map((day) => valueOf(day)),
    ...reference.trend,
    ...reference.bands.flatMap((band) => (band ? [band.upper] : [])),
  );
  const scaleMax = niceCeiling(maxAmount);
  const formatAxis = (value: number) =>
    activeMetric === "qty"
      ? `${qty(value, locale)}${singleUom ? ` ${singleUom}` : ""}`
      : axisMoney(value, visible[0].currency, locale);
  const formatMeasure = (value: number, currency: string) =>
    activeMetric === "qty"
      ? `${qty(value, locale)}${singleUom ? ` ${singleUom}` : ""}`
      : money(value, currency, locale);
  const innerW = W - PAD.l - PAD.r;
  const slot = Math.min(innerW / visible.length, 112);
  const plotW = slot * visible.length;
  const plotX = PAD.l + (innerW - plotW) / 2;
  const rotateLabels = slot < 56;
  const padB = rotateLabels ? 68 : PAD.b;
  const chartH = H - PAD.b + padB;
  const innerH = chartH - PAD.t - padB;
  const xAt = (index: number) => plotX + slot * index + slot / 2;
  const yAt = (value: number) => PAD.t + innerH - (value / scaleMax) * innerH;
  const products = (() => {
    if (!focus) return [];
    const grouped = new Map<string, NamedLine>();
    for (const item of focus.items) {
      const existing = grouped.get(item.itemId);
      if (!existing) {
        grouped.set(item.itemId, { ...item });
        continue;
      }
      existing.qty += item.qty;
      existing.amount += item.amount;
    }
    return [...grouped.values()].sort((left, right) => right.amount - left.amount || left.code.localeCompare(right.code));
  })();
  const area = bandArea(reference.bands, xAt, yAt);
  const baselinePath = reference.bands
    .map((band, index) =>
      band == null
        ? null
        : `${index === 0 || reference.bands[index - 1] == null ? "M" : "L"} ${xAt(index)} ${yAt(band.baseline)}`,
    )
    .filter(Boolean)
    .join(" ");
  const trendPath =
    reference.trend.length > 1
      ? reference.trend.map((value, index) => `${index === 0 ? "M" : "L"} ${xAt(index)} ${yAt(value)}`).join(" ")
      : "";
  const barW = Math.min(36, slot * 0.46);
  const marks = monthMarks(visible, bucket);

  return (
    <figure className="vp-panel space-y-3">
      <figcaption className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0 space-y-0.5">
            <span className="block text-lg font-semibold tracking-tight text-balance text-ink">{copy.chartTitle}</span>
            {caption ? (
              <span className="block text-sm text-ink-muted tabular-nums">{caption}</span>
            ) : null}
          </div>
          {controls}
        </div>
        <span className="block max-w-[65ch] text-sm leading-relaxed text-pretty text-ink-muted">
          {activeMetric === "qty" && singleUom
            ? copy.chartPurchaseQtyNote.replace("{uom}", singleUom)
            : copy.chartPurchaseNote}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${chartH}`}
        className="w-full h-auto"
        role="img"
        aria-label={`${copy.chartPurchaseAria
          .replace("{count}", String(visible.reduce((sum, day) => sum + day.items.length, 0)))
          .replace("{days}", String(visible.length))}${trendPath || area ? `. ${copy.chartPurchaseAriaRef}` : ""}`}
        onMouseLeave={() => setHover(null)}
      >
        {[0, 0.5, 1].map((fraction) => {
          const value = scaleMax * fraction;
          const y = yAt(value);
          return (
            <g key={fraction} pointerEvents="none">
              <line
                x1={PAD.l}
                x2={W - PAD.r}
                y1={y}
                y2={y}
                stroke={fraction === 0 ? "var(--line-strong)" : "var(--line)"}
                strokeWidth="1"
              />
              <text
                x={PAD.l - 8}
                y={y + 4}
                textAnchor="end"
                fill="var(--ink-muted)"
                fontSize="11"
                fontFamily="Atkinson Hyperlegible, Segoe UI, sans-serif"
              >
                {formatAxis(value)}
              </text>
            </g>
          );
        })}
        {marks.map((mark) => {
          const left = plotX + slot * mark.index;
          const label = monthMarkLabel(mark, slot * mark.count, bucket, locale);
          return (
            <g key={mark.key} pointerEvents="none">
              {mark.index > 0 ? (
                <line
                  x1={left}
                  x2={left}
                  y1={PAD.t - 12}
                  y2={PAD.t + innerH}
                  stroke="var(--line-strong)"
                  strokeWidth="1.25"
                  strokeDasharray="4 3"
                />
              ) : null}
              {label ? (
                <text
                  x={left + 5}
                  y={PAD.t - 6}
                  fill="var(--ink-muted)"
                  fontSize="11"
                  fontWeight="600"
                  fontFamily="Atkinson Hyperlegible, Segoe UI, sans-serif"
                >
                  {label}
                </text>
              ) : null}
            </g>
          );
        })}
        <rect
          x={plotX + slot * active}
          y={PAD.t}
          width={slot}
          height={innerH}
          fill="var(--surface-sunken)"
          opacity="0.9"
          pointerEvents="none"
        />
        {area ? <path d={area} fill="var(--teal-soft)" stroke="none" pointerEvents="none" /> : null}
        {baselinePath ? (
          <path
            d={baselinePath}
            fill="none"
            stroke="var(--teal-deep)"
            strokeWidth="1.5"
            strokeDasharray="2 3"
            strokeLinejoin="round"
            pointerEvents="none"
          />
        ) : null}
        {visible.map((day, index) => {
          const x = xAt(index);
          const dayVal = valueOf(day);
          const height = (dayVal / scaleMax) * innerH;
          const y = PAD.t + innerH - height;
          const selected = index === active;
          const band = reference.bands[index];
          const outside = band == null ? null : dayVal > band.upper ? "above" : dayVal < band.lower ? "below" : "within";
          const trendValue = reference.trend[index];
          const versusTrend =
            trendValue == null ? "on" : dayVal > trendValue ? "over" : dayVal < trendValue ? "under" : "on";
          const fill =
            versusTrend === "over" ? "var(--chart-hot)" : versusTrend === "under" ? "var(--chart-fresh)" : "var(--teal)";
          const trendWords =
            versusTrend === "over" ? copy.chartOverTrend : versusTrend === "under" ? copy.chartUnderTrend : copy.chartOnTrend;
          const label = dayLabel(day.day, bucket, locale);
          const labelY = PAD.t + innerH + (rotateLabels ? 16 : 18);
          return (
            <g
              key={day.day}
              role="button"
              tabIndex={0}
              aria-pressed={selected}
              aria-label={`${label}, ${formatMeasure(dayVal, day.currency)}, ${trendWords}${outside === "above" ? `, ${copy.statusAbove}` : outside === "below" ? `, ${copy.statusBelow}` : outside === "within" ? `, ${copy.statusWithin}` : ""}`}
              className="cursor-pointer outline-none focus-visible:[&_rect]:stroke-[var(--focus)]"
              onMouseEnter={() => setHover(index)}
              onFocus={() => setHover(index)}
              onClick={() => setHover(index)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  setHover(index);
                }
                if (event.key === "ArrowRight") {
                  event.preventDefault();
                  setHover(Math.min(index + 1, visible.length - 1));
                }
                if (event.key === "ArrowLeft") {
                  event.preventDefault();
                  setHover(Math.max(index - 1, 0));
                }
              }}
            >
              <rect x={plotX + slot * index} y={PAD.t} width={slot} height={innerH} fill="transparent" />
              {dayVal > 0 ? (
                <rect
                  x={x - barW / 2}
                  y={y}
                  width={barW}
                  height={Math.max(height, 2)}
                  rx="1"
                  fill={fill}
                  stroke={selected ? "var(--focus)" : "transparent"}
                  strokeWidth="2"
                />
              ) : selected ? (
                <line
                  x1={x - barW / 2}
                  x2={x + barW / 2}
                  y1={PAD.t + innerH}
                  y2={PAD.t + innerH}
                  stroke="var(--focus)"
                  strokeWidth="2"
                  strokeLinecap="round"
                />
              ) : null}
              {dayVal > 0 && slot >= 72 ? (
                <text
                  x={x}
                  y={Math.max(y - 8, PAD.t + 12)}
                  textAnchor="middle"
                  fill="var(--ink)"
                  fontSize="12"
                  fontFamily="Atkinson Hyperlegible, Segoe UI, sans-serif"
                  pointerEvents="none"
                >
                  {formatAxis(dayVal)}
                </text>
              ) : null}
              <text
                x={x}
                y={labelY}
                textAnchor={rotateLabels ? "end" : "middle"}
                transform={rotateLabels ? `rotate(-40 ${x} ${labelY})` : undefined}
                fill={selected ? "var(--ink)" : "var(--ink-muted)"}
                fontSize="12"
                fontFamily="Atkinson Hyperlegible, Segoe UI, sans-serif"
                pointerEvents="none"
              >
                {label}
              </text>
            </g>
          );
        })}
        {trendPath ? (
          <g pointerEvents="none">
            <path d={trendPath} fill="none" stroke="var(--ink)" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
            {reference.trend.map((value, index) => (
              <circle key={visible[index]?.day ?? index} cx={xAt(index)} cy={yAt(value)} r="3.5" fill="var(--surface-raised)" stroke="var(--ink)" strokeWidth="1.75" />
            ))}
          </g>
        ) : null}
      </svg>
      {focus ? (
        <div className="vp-chart-readout" role="status" aria-live="polite">
          <span className="vp-chart-readout__period">
            {dayLabel(focus.day, bucket, locale)}
            <span className="code font-normal text-ink-muted"> · {focus.day}</span>
          </span>
          <span className="vp-chart-readout__metrics">
            {singleUom ? `${qty(focus.qty, locale)} ${singleUom} · ` : ""}
            {money(focus.amount, focus.currency, locale)}
            {" · "}
            {copy.chartPurchaseCount.replace("{count}", String(focus.items.length))}
            {focusTrend != null
              ? ` · ${
                  valueOf(focus) > focusTrend
                    ? copy.chartOverTrend
                    : valueOf(focus) < focusTrend
                      ? copy.chartUnderTrend
                      : copy.chartOnTrend
                } · ${copy.chartTrend} ${formatMeasure(focusTrend, focus.currency)}`
              : ""}
            {focusBand
              ? ` · ${
                  valueOf(focus) > focusBand.upper
                    ? copy.statusAbove
                    : valueOf(focus) < focusBand.lower
                      ? copy.statusBelow
                      : copy.statusWithin
                } · ${copy.baseline} ${formatMeasure(focusBand.baseline, focus.currency)}`
              : ""}
          </span>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        {trendPath ? (
          <>
            <span className="inline-flex items-center gap-2">
              <svg width="22" height="10" aria-hidden="true">
                <rect x="7" y="1" width="8" height="8" rx="1" fill="var(--chart-fresh)" />
              </svg>
              <span>{copy.chartUnderTrend}</span>
            </span>
            <span className="inline-flex items-center gap-2">
              <svg width="22" height="10" aria-hidden="true">
                <rect x="7" y="1" width="8" height="8" rx="1" fill="var(--chart-hot)" />
              </svg>
              <span>{copy.chartOverTrend}</span>
            </span>
          </>
        ) : (
          <span className="inline-flex items-center gap-2">
            <svg width="22" height="10" aria-hidden="true">
              <rect x="7" y="1" width="8" height="8" rx="1" fill="var(--teal)" />
            </svg>
            <span>{copy.chartTitle}</span>
          </span>
        )}
        {trendPath ? (
          <span className="inline-flex items-center gap-2" title={copy.chartTrendHelp}>
            <svg width="22" height="6" aria-hidden="true">
              <line x1="1" x2="21" y1="3" y2="3" stroke="var(--ink)" strokeWidth="1.75" />
            </svg>
            <span>{copy.chartTrend}</span>
          </span>
        ) : null}
        {area ? (
          <span className="inline-flex items-center gap-2 text-ink-muted" title={copy.chartPurchaseBandHelp}>
            <svg width="22" height="10" aria-hidden="true">
              <rect x="1" y="1" width="20" height="8" fill="var(--teal-soft)" />
              <line x1="1" x2="21" y1="5" y2="5" stroke="var(--teal-deep)" strokeWidth="1.5" strokeDasharray="2 3" />
            </svg>
            <span>
              {copy.chartPurchaseBand}
              {window && window.lookback > 0 ? ` · ${window.lookback}` : ""}
            </span>
          </span>
        ) : null}
        {marks.length > 1 ? (
          <span className="inline-flex items-center gap-2 text-ink-muted">
            <svg width="22" height="12" aria-hidden="true">
              <line x1="11" x2="11" y1="0" y2="12" stroke="var(--line-strong)" strokeWidth="1.25" strokeDasharray="4 3" />
            </svg>
            <span>{bucket === "month" ? copy.chartYearChange : copy.chartMonthChange}</span>
          </span>
        ) : null}
      </div>
      {focus && products.length > 0 ? (
        <div className="space-y-3 border-t border-line/70 pt-3">
          <div className="hidden text-xs font-medium tracking-wide text-ink-muted sm:grid sm:grid-cols-[minmax(0,1fr)_6rem_8.5rem]">
            <span>{copy.chartColProduct}</span>
            <span className="text-right">{copy.chartColQty}</span>
            <span className="text-right">{copy.chartColAmount}</span>
          </div>
          <ul className="vp-purchase-breakdown divide-y divide-line/70">
            {products.map((item) => {
              const share = focus.amount > 0 ? Math.min(100, (item.amount / focus.amount) * 100) : 0;
              const unit = item.qty > 0 ? item.amount / item.qty : item.unitCost;
              return (
                <li
                  key={item.itemId}
                  className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-0.5 py-2.5 sm:grid-cols-[minmax(0,1fr)_6rem_8.5rem]"
                >
                  <span className="min-w-0">
                    <span className="code text-sm text-ink">{item.code}</span>
                    {item.name ? (
                      <span className="mt-0.5 block text-sm leading-snug text-pretty text-ink">{item.name}</span>
                    ) : null}
                    <span className="mt-0.5 block text-xs tabular-nums text-ink-muted">
                      {copy.chartEach.replace("{money}", money(unit, item.currency, locale))}
                    </span>
                    <span className="mt-1.5 block h-1 max-w-xs bg-surface-sunken" aria-hidden="true">
                      <span
                        className="block h-full"
                        style={{
                          width: `${share}%`,
                          background:
                            focusTrend != null && focus.amount > focusTrend
                              ? "var(--chart-hot)"
                              : focusTrend != null && focus.amount < focusTrend
                                ? "var(--chart-fresh)"
                                : "var(--teal)",
                        }}
                      />
                    </span>
                  </span>
                  <span className="text-sm tabular-nums text-ink sm:text-right">
                    {qty(item.qty, locale)} {item.uom}
                  </span>
                  <span className="text-sm font-medium tabular-nums text-right text-ink">
                    {money(item.amount, item.currency, locale)}
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
    </figure>
  );
}
