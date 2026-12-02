"use client";

import type { CSSProperties, ReactNode } from "react";
import { useId } from "react";

import { useMessages } from "@/i18n/LocaleProvider";
import { sparkValues } from "@/lib/insightsKpisSpark";

export { sparkValues };

export type InsightKpiTone = "neutral" | "ok" | "warn" | "risk" | "excess";

export type InsightKpiDeltaDir = "up" | "down" | "flat";

export type InsightKpi = {
  id: string;
  label: string;
  /** Primary figure — money, ratio, or em dash. */
  value: string;
  /** Secondary line (movement/place counts, notes). */
  detail?: string;
  tone?: InsightKpiTone;
  /** Optional delta vs prior period when the API supplies it. */
  delta?: string | null;
  /** Semantic direction for the delta line (color, not color-only). */
  deltaDir?: InsightKpiDeltaDir | null;
  /** Mini trend (oldest → newest). Drawn when length ≥ 2. */
  spark?: number[] | null;
};

type GridProps = {
  items: InsightKpi[];
  /** Screen-reader name for the strip. */
  ariaLabel: string;
  /** Visible section legend (Label role); defaults to ariaLabel when omitted. */
  title?: string;
  /** Explains what this strip measures (hover / focus “?” beside the title). */
  titleHelp?: string;
  /** Pressure row is always three stock metrics — keep one line on tablet+. */
  layout?: "auto" | "pressure";
};

function KpiSectionTitleHelp({ description, titleId }: { description: string; titleId: string }) {
  const t = useMessages();
  const tipId = useId();
  return (
    <span className="relative inline-flex group">
      <button
        type="button"
        className="vp-field-help inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-teal/40 bg-surface-raised text-[11px] font-bold leading-none tracking-tight text-teal-deep transition-colors hover:border-teal hover:bg-teal hover:text-surface-raised focus:outline-none focus-visible:ring-2 focus-visible:ring-teal"
        aria-label={t.common.fieldHelp}
        aria-describedby={tipId}
      >
        ?
      </button>
      <span
        id={tipId}
        role="tooltip"
        aria-labelledby={titleId}
        className="pointer-events-none absolute left-0 top-full z-20 mt-1.5 w-[min(20rem,calc(100vw-2.5rem))] rounded border border-line bg-surface-raised px-2.5 py-2 text-left text-xs font-normal normal-case tracking-normal leading-snug text-ink shadow-[var(--shadow-lift)] opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100"
      >
        {description}
      </span>
    </span>
  );
}

/** Compact SVG spark for KPI cards. Decorative; the value/delta carry the numbers. */
export function KpiSpark({ values, tone = "neutral" }: { values: number[]; tone?: InsightKpiTone }) {
  if (values.length < 2) return null;
  const width = 72;
  const height = 22;
  const pad = 1.5;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const points = values
    .map((value, index) => {
      const x = pad + (index / (values.length - 1)) * (width - pad * 2);
      const y = height - pad - ((value - min) / span) * (height - pad * 2);
      return `${x},${y}`;
    })
    .join(" ");
  const rising = values[values.length - 1] >= values[0];
  return (
    <svg
      className="vp-insight-kpi__spark"
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden="true"
      data-tone={tone}
      data-dir={rising ? "up" : "down"}
    >
      <polyline
        className="vp-insight-kpi__spark-line"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinejoin="round"
        strokeLinecap="round"
        pathLength={100}
        points={points}
      />
    </svg>
  );
}

/**
 * Scan-first KPI strip for Insights reports. Replaces flat measure/money/count
 * tables so directors see hierarchy (value → detail → tone) before diving into tables.
 */
export function InsightKpiGrid({ items, ariaLabel, title, titleHelp, layout = "auto" }: GridProps) {
  if (items.length === 0) return null;
  const legend = title ?? ariaLabel;
  const count = items.length;
  const sectionId = `kpi-section-${items[0].id}`;
  return (
    <section className="vp-insight-kpi-section" aria-labelledby={sectionId}>
      <div className="vp-insight-kpi-section__head">
        <h3 id={sectionId} className="vp-insight-kpi-section__title">
          {legend}
        </h3>
        {titleHelp ? <KpiSectionTitleHelp description={titleHelp} titleId={sectionId} /> : null}
      </div>
      <ul
        className="vp-insight-kpi-grid"
        aria-label={ariaLabel}
        data-layout={layout === "pressure" ? "pressure" : undefined}
        data-count={count <= 4 ? String(count) : undefined}
      >
        {items.map((item, index) => (
          <li
            key={item.id}
            className="vp-insight-kpi"
            data-tone={item.tone ?? "neutral"}
            style={{ "--vp-kpi-i": index } as CSSProperties}
          >
            <div className="vp-insight-kpi__head">
              <p className="vp-insight-kpi__label">{item.label}</p>
              {item.spark && item.spark.length >= 2 ? <KpiSpark values={item.spark} tone={item.tone} /> : null}
            </div>
            <div className="vp-insight-kpi__metrics">
              <p className="vp-insight-kpi__value tabular-nums text-pretty">{item.value}</p>
              {item.delta ? (
                <p
                  className="vp-insight-kpi__delta tabular-nums"
                  data-dir={item.deltaDir ?? undefined}
                >
                  {item.delta}
                </p>
              ) : null}
            </div>
            {item.detail ? <p className="vp-insight-kpi__detail text-pretty">{item.detail}</p> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

export type ExpiryBucket = {
  key: string;
  label: string;
  lots: number;
  moneyLabel: string;
  tone: InsightKpiTone;
};

type BucketChartProps = {
  title: string;
  buckets: ExpiryBucket[];
  empty: ReactNode;
};

/**
 * Horizontal exposure bars for expiry buckets — compares lot counts without a chart library.
 */
export function ExpiryBucketChart({ title, buckets, empty }: BucketChartProps) {
  if (buckets.length === 0) return <>{empty}</>;
  const peak = Math.max(1, ...buckets.map((bucket) => bucket.lots));
  return (
    <section className="vp-insight-bucket-chart space-y-2.5" aria-label={title}>
      <h3 className="text-lg font-semibold tracking-tight text-ink">{title}</h3>
      <ul className="space-y-2.5">
        {buckets.map((bucket) => {
          const width = `${Math.max(4, (bucket.lots / peak) * 100)}%`;
          return (
            <li key={bucket.key} className="min-w-0">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 text-sm">
                <span className="font-medium text-ink">{bucket.label}</span>
                <span className="tabular-nums text-ink-muted">
                  {bucket.lots}
                  {bucket.moneyLabel && bucket.moneyLabel !== "—" ? ` · ${bucket.moneyLabel}` : ""}
                </span>
              </div>
              <div className="vp-insight-bucket-track" aria-hidden="true">
                <div className="vp-insight-bucket-fill" data-tone={bucket.tone} style={{ width }} />
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
