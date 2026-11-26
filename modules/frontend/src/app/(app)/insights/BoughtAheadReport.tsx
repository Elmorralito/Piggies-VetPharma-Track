"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";

type Money = { currency: string; amount: string };
type SpendGroup = {
  group: { key: string };
  money?: Money[];
  quantity?: string;
};
type PurchasingGroups = {
  committed: { groups: SpendGroup[] };
};
type TrackingItem = {
  item_id: string;
  item_code: string;
  item_name: string;
  site_code: string;
  quantity_uom: string;
  chart: { period_start: string; ordered: string }[];
};

type Row = {
  key: string;
  itemId: string;
  code: string;
  name: string;
  site: string;
  uom: string;
  previousStart: string;
  laterStart: string;
  previous: string;
  later: string;
  before: number;
  after: number;
  units: number;
  money: Money[];
};

const cell = "px-2.5 sm:px-3 py-2.5";
const numCell = `${cell} text-right tabular-nums whitespace-nowrap`;

function tagOf(locale: string): string {
  return locale === "es_LATAM" ? "es-CO" : "en-US";
}

function localIso(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

function span(bucket: "week" | "month", from: string, to: string): { chart_from: string; chart_to: string } {
  if (from && to && from <= to) return { chart_from: from, chart_to: to };
  const end = new Date();
  const start = new Date(end);
  if (bucket === "week") start.setDate(start.getDate() - 7 * 11);
  else start.setMonth(start.getMonth() - 5);
  return { chart_from: localIso(start), chart_to: to || localIso(end) };
}

function formatQty(value: number, locale: string): string {
  return new Intl.NumberFormat(tagOf(locale), { maximumFractionDigits: 2 }).format(value);
}

function formatMoney(rows: Money[], locale: string): string {
  if (rows.length === 0) return "—";
  return rows
    .map((row) =>
      new Intl.NumberFormat(tagOf(locale), {
        style: "currency",
        currency: row.currency,
        maximumFractionDigits: 0,
      })
        .format(Number(row.amount))
        .replaceAll(" ", "\u00a0"),
    )
    .join("\u00a0· ");
}

function periodLabel(iso: string, bucket: "week" | "month", locale: string): string {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(year, (month || 1) - 1, day || 1));
  const tag = locale === "es_LATAM" ? "es" : "en";
  if (bucket === "month") {
    return date.toLocaleDateString(tag, { month: "short", year: "numeric", timeZone: "UTC" });
  }
  return date.toLocaleDateString(tag, { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
}

function unitPrices(groups: SpendGroup[]): Map<string, Money> {
  const prices = new Map<string, Money>();
  for (const group of groups) {
    const quantity = Number(group.quantity);
    const money = group.money?.[0];
    if (!money || !Number.isFinite(quantity) || quantity <= 0) continue;
    prices.set(group.group.key, { currency: money.currency, amount: String(Number(money.amount) / quantity) });
  }
  return prices;
}

function rises(items: TrackingItem[], prices: Map<string, Money>, bucket: "week" | "month", locale: string): Row[] {
  const rows: Row[] = [];
  for (const item of items) {
    const points = [...item.chart].sort((left, right) => left.period_start.localeCompare(right.period_start));
    const price = prices.get(item.item_id);
    for (let index = 1; index < points.length; index += 1) {
      const before = Number(points[index - 1]!.ordered) || 0;
      const after = Number(points[index]!.ordered) || 0;
      if (before <= 1e-9 || after <= before + 1e-9) continue;
      const units = after - before;
      const previousStart = points[index - 1]!.period_start;
      const laterStart = points[index]!.period_start;
      rows.push({
        key: `${item.item_id}-${item.site_code}-${previousStart}`,
        itemId: item.item_id,
        code: item.item_code,
        name: item.item_name,
        site: item.site_code,
        uom: item.quantity_uom,
        previousStart,
        laterStart,
        previous: periodLabel(previousStart, bucket, locale),
        later: periodLabel(laterStart, bucket, locale),
        before,
        after,
        units,
        money: price ? [{ currency: price.currency, amount: String(units * Number(price.amount)) }] : [],
      });
    }
  }
  return rows.sort((left, right) => right.units - left.units || left.code.localeCompare(right.code));
}

export type BoughtAheadFocus = {
  periodStart: string;
  itemId?: string;
  siteCode?: string;
  pinned?: boolean;
};

export function BoughtAheadReport({
  siteId,
  bucket = "month",
  focus = null,
}: {
  siteId?: string;
  bucket?: "week" | "month";
  /** When set (Balance chart scrub/pin), filter and highlight rises into that period. */
  focus?: BoughtAheadFocus | null;
}) {
  const copy = useMessages().insights;
  const { locale } = useLocale();
  const search = useSearchParams();
  const site = siteId ?? search.get("site_id") ?? "";
  const from = search.get("from") ?? "";
  const to = search.get("to") ?? "";
  const itemId = search.get("item_id") ?? "";
  const [rows, setRows] = useState<Row[] | null>(null);
  const sectionRef = useRef<HTMLElement | null>(null);
  const linked = Boolean(focus?.periodStart);

  useEffect(() => {
    let live = true;
    const dates = span(bucket, from, to);
    const trackingParams: Record<string, string> = {
      period: "current",
      limit: "1000",
      chart_from: dates.chart_from,
      chart_to: dates.chart_to,
      chart_bucket: bucket,
    };
    if (site) trackingParams.site_id = site;
    if (itemId) trackingParams.item_id = itemId;
    const priceParams: Record<string, string> = { group_by: "item", limit: "500" };
    if (site) priceParams.site_id = site;
    Promise.all([
      apiFetch<{ items: TrackingItem[] }>("consumption-tracking", { searchParams: trackingParams }),
      apiFetch<PurchasingGroups>("insights/purchasing", { searchParams: priceParams }).catch(() => ({
        committed: { groups: [] as SpendGroup[] },
      })),
    ])
      .then(([tracking, purchasing]) => {
        if (live) setRows(rises(tracking.items ?? [], unitPrices(purchasing.committed.groups), bucket, locale));
      })
      .catch(() => {
        if (live) setRows([]);
      });
    return () => {
      live = false;
    };
  }, [site, from, to, itemId, bucket, locale]);

  const focusedRows = useMemo(() => {
    if (!rows || !focus?.periodStart) return rows;
    const period = focus.periodStart;
    const inPeriod = rows.filter((row) => row.laterStart === period || row.previousStart === period);
    if (inPeriod.length === 0) return [];
    const chartItem = focus.itemId;
    const chartSite = focus.siteCode;
    return [...inPeriod].sort((left, right) => {
      const leftMatch = chartItem && left.itemId === chartItem && (!chartSite || left.site === chartSite) ? 0 : 1;
      const rightMatch = chartItem && right.itemId === chartItem && (!chartSite || right.site === chartSite) ? 0 : 1;
      if (leftMatch !== rightMatch) return leftMatch - rightMatch;
      return right.units - left.units || left.code.localeCompare(right.code);
    });
  }, [rows, focus]);

  const focusLabel = focus?.periodStart ? periodLabel(focus.periodStart, bucket, locale) : null;

  useEffect(() => {
    if (!focus?.pinned || !focus.periodStart || !sectionRef.current) return;
    if (typeof window === "undefined") return;
    // Only nudge into view when the operator pins a period — hover alone should not jump the page.
    const rect = sectionRef.current.getBoundingClientRect();
    if (rect.top > 0 && rect.top < window.innerHeight * 0.72) return;
    sectionRef.current.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [focus?.pinned, focus?.periodStart]);

  const displayRows = focusedRows;
  const showingFocus = linked && displayRows != null;

  return (
    <section
      ref={sectionRef}
      className="vp-bought-ahead space-y-2.5 min-w-0"
      aria-label={copy.overbuy}
      data-linked={linked ? "true" : undefined}
      data-pinned={focus?.pinned ? "true" : undefined}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h3 className="text-lg font-semibold tracking-tight text-ink m-0">{copy.overbuy}</h3>
        {showingFocus && focusLabel ? (
          <p className="vp-bought-ahead__focus m-0 text-xs font-medium text-teal-deep" role="status" aria-live="polite">
            {copy.boughtAheadFocus
              .replace("{period}", focusLabel)
              .replace("{count}", String(displayRows?.length ?? 0))}
            {focus?.pinned ? ` · ${copy.boughtAheadPinned}` : ""}
          </p>
        ) : null}
      </div>
      <p className="text-sm text-ink-muted leading-relaxed text-pretty m-0">
        {linked ? copy.boughtAheadNoteLinked : copy.boughtAheadNote}
      </p>
      {displayRows == null ? (
        <p className="text-sm text-ink-muted" role="status" data-report-pending="true">
          {copy.loading}
        </p>
      ) : displayRows.length === 0 ? (
        <p className="text-sm text-ink-muted py-2" role="status">
          {linked ? copy.boughtAheadEmptyFocus.replace("{period}", focusLabel ?? "") : copy.empty}
        </p>
      ) : (
        <div className="overflow-x-auto border border-line/70 rounded-sm">
          <table className="w-full text-sm">
            <thead className="bg-surface-sunken text-left">
              <tr>
                <th className={`${cell} font-medium`}>{copy.product}</th>
                <th className={`${cell} font-medium`}>{copy.site}</th>
                <th className={`${cell} font-medium`}>{copy.previousPeriod}</th>
                <th className={`${cell} font-medium`}>{copy.laterPeriod}</th>
                <th className={`${cell} font-medium text-right`}>{copy.increase}</th>
                <th className={`${cell} font-medium text-right`}>{copy.money}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {displayRows.map((row) => {
                const chartMatch =
                  Boolean(focus?.itemId) &&
                  row.itemId === focus?.itemId &&
                  (!focus.siteCode || row.site === focus.siteCode);
                const intoFocus = linked && row.laterStart === focus?.periodStart;
                return (
                  <tr
                    key={row.key}
                    className="align-top vp-bought-ahead__row"
                    data-chart-match={chartMatch ? "true" : undefined}
                    data-into-focus={intoFocus ? "true" : undefined}
                  >
                    <td className={cell}>
                      <Link
                        href={`/catalog/items/${row.itemId}`}
                        className="underline underline-offset-2 text-teal hover:text-teal-deep"
                      >
                        {row.code}
                      </Link>
                      <span className="block text-xs text-ink-muted break-words">{row.name}</span>
                    </td>
                    <td className={cell}>{row.site}</td>
                    <td className={cell}>
                      {row.previous}
                      <span className="block text-xs text-ink-muted tabular-nums">
                        {formatQty(row.before, locale)} {row.uom}
                      </span>
                    </td>
                    <td className={cell}>
                      {row.later}
                      <span className="block text-xs text-ink-muted tabular-nums">
                        {formatQty(row.after, locale)} {row.uom}
                      </span>
                    </td>
                    <td className={numCell}>
                      +{formatQty(row.units, locale)} <span className="text-ink-muted">{row.uom}</span>
                    </td>
                    <td className={numCell}>{formatMoney(row.money, locale)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
