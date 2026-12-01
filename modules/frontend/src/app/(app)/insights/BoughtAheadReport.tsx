"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import {
  PrefsTable,
  TableFilterControl,
  TablePrefsControl,
  TableRefreshButton,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";

import { isPrintingDashboard, subscribePrintingDashboard } from "./dashboardConfig";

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

/** Match Balance table band chips: over → block, within → ok, under → warn. */
type SignedDeltaTone = "pos" | "zero" | "neg";

const SIGNED_DELTA_BADGE: Record<SignedDeltaTone, string> = {
  pos: "bg-block-soft text-block border-block",
  zero: "bg-ok-soft text-ok border-ok",
  neg: "bg-warn-soft text-warn border-warn",
};

function signedDeltaTone(value: number): SignedDeltaTone {
  if (value > 1e-9) return "pos";
  if (value < -1e-9) return "neg";
  return "zero";
}

function formatSignedQty(value: number, locale: string): string {
  const abs = formatQty(Math.abs(value), locale);
  if (value > 1e-9) return `+${abs}`;
  if (value < -1e-9) return `−${abs}`;
  return abs;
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
  itemId: itemIdProp,
  bucket = "month",
  range = null,
  focus = null,
}: {
  siteId?: string;
  itemId?: string;
  bucket?: "week" | "month";
  /** When set (Balance chart window), prefer this over URL from/to. */
  range?: { from: string; to: string } | null;
  /** When set (Balance chart scrub/pin), filter and highlight rises into that period. */
  focus?: BoughtAheadFocus | null;
}) {
  const messages = useMessages();
  const copy = messages.insights;
  const common = messages.common;
  const { locale } = useLocale();
  const { auth } = useSelectedBin();
  const search = useSearchParams();
  const site = siteId ?? search.get("site_id") ?? "";
  const from = range?.from || search.get("from") || "";
  const to = range?.to || search.get("to") || "";
  const itemId = itemIdProp || search.get("item_id") || "";
  const [rows, setRows] = useState<Row[] | null>(null);
  const [loading, setLoading] = useState(true);
  const sectionRef = useRef<HTMLElement | null>(null);
  const fetchGen = useRef(0);
  const linked = Boolean(focus?.periodStart);
  const printing = useSyncExternalStore(subscribePrintingDashboard, isPrintingDashboard, () => false);

  const columns = useMemo<TableColumnDef[]>(
    () => [
      { id: "product", label: copy.product, defaultOrder: 0, dataType: "text" },
      { id: "site", label: copy.site, defaultOrder: 1, dataType: "text" },
      { id: "previous", label: copy.previousPeriod, defaultOrder: 2, dataType: "date" },
      { id: "later", label: copy.laterPeriod, defaultOrder: 3, dataType: "date" },
      { id: "increase", label: copy.increase, defaultOrder: 4, dataType: "number" },
      { id: "money", label: copy.money, defaultOrder: 5, dataType: "number" },
    ],
    [copy.increase, copy.laterPeriod, copy.money, copy.previousPeriod, copy.product, copy.site],
  );

  const prefs = useTablePrefs("insights.boughtAhead", columns, { userId: auth?.user_id });

  const reload = useCallback(async () => {
    const gen = ++fetchGen.current;
    setLoading(true);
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
    try {
      const [tracking, purchasing] = await Promise.all([
        apiFetch<{ items: TrackingItem[] }>("consumption-tracking", { searchParams: trackingParams }),
        apiFetch<PurchasingGroups>("insights/purchasing", { searchParams: priceParams }).catch(() => ({
          committed: { groups: [] as SpendGroup[] },
        })),
      ]);
      if (gen !== fetchGen.current) return;
      setRows(rises(tracking.items ?? [], unitPrices(purchasing.committed.groups), bucket, locale));
    } catch {
      if (gen !== fetchGen.current) return;
      setRows([]);
    } finally {
      if (gen === fetchGen.current) setLoading(false);
    }
  }, [bucket, from, itemId, locale, site, to]);

  useEffect(() => {
    void reload();
    return () => {
      fetchGen.current += 1;
    };
  }, [reload]);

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

  const filterAndSortRows = prefs.filterAndSortRows;
  const sortedRows = useMemo(() => {
    const list = focusedRows ?? [];
    return filterAndSortRows(list, (row, columnId) => {
      switch (columnId) {
        case "product":
          return row.code;
        case "site":
          return row.site;
        case "previous":
          return row.previousStart;
        case "later":
          return row.laterStart;
        case "increase":
          return row.units;
        case "money":
          return row.money.reduce((sum, part) => sum + (Number(part.amount) || 0), 0);
        default:
          return "";
      }
    });
  }, [focusedRows, filterAndSortRows]);

  const paging = usePagedList(sortedRows, prefs.pageSize);
  const focusKey = `${focus?.periodStart ?? ""}:${focus?.itemId ?? ""}:${focus?.siteCode ?? ""}`;

  useEffect(() => {
    paging.setPageIndex(0);
    // Reset when Balance chart focus changes even if row count stays the same.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- pageIndex setter is stable enough for focus resets
  }, [focusKey]);

  const focusLabel = focus?.periodStart ? periodLabel(focus.periodStart, bucket, locale) : null;
  const displayRows = printing ? sortedRows : paging.pageRows;
  const showingFocus = linked && focusedRows != null;

  useEffect(() => {
    if (!focus?.pinned || !focus.periodStart || !sectionRef.current) return;
    if (typeof window === "undefined") return;
    // Only nudge into view when the operator pins a period — hover alone should not jump the page.
    const rect = sectionRef.current.getBoundingClientRect();
    if (rect.top > 0 && rect.top < window.innerHeight * 0.72) return;
    sectionRef.current.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [focus?.pinned, focus?.periodStart]);

  const renderCell = useCallback(
    (column: TableColumnDef, row: Row) => {
      switch (column.id) {
        case "product":
          return (
            <>
              <Link
                href={`/catalog/items/${row.itemId}`}
                className="underline underline-offset-2 text-teal hover:text-teal-deep"
              >
                {row.code}
              </Link>
              <span className="block text-xs text-ink-muted break-words">{row.name}</span>
            </>
          );
        case "site":
          return row.site;
        case "previous":
          return (
            <>
              {row.previous}
              <span className="block text-xs text-ink-muted tabular-nums">
                {formatQty(row.before, locale)} {row.uom}
              </span>
            </>
          );
        case "later":
          return (
            <>
              {row.later}
              <span className="block text-xs text-ink-muted tabular-nums">
                {formatQty(row.after, locale)} {row.uom}
              </span>
            </>
          );
        case "increase": {
          const tone = signedDeltaTone(row.units);
          return (
            <span
              className={`inline-flex items-baseline gap-1 border rounded-sm px-1.5 py-0.5 text-[11px] font-semibold tabular-nums ${SIGNED_DELTA_BADGE[tone]}`}
            >
              {formatSignedQty(row.units, locale)}
              <span className="font-normal opacity-80">{row.uom}</span>
            </span>
          );
        }
        case "money":
          return formatMoney(row.money, locale);
        default:
          return null;
      }
    },
    [locale],
  );

  return (
    <section
      ref={sectionRef}
      className="vp-bought-ahead space-y-2.5 min-w-0"
      aria-label={copy.overbuy}
      aria-busy={loading || undefined}
      data-linked={linked ? "true" : undefined}
      data-pinned={focus?.pinned ? "true" : undefined}
    >
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        <div className="min-w-0 max-w-[65ch] space-y-1">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h3 className="text-lg font-semibold tracking-tight text-ink m-0">{copy.overbuy}</h3>
            {showingFocus && focusLabel ? (
              <p className="vp-bought-ahead__focus m-0 text-xs font-medium text-teal-deep" role="status" aria-live="polite">
                {copy.boughtAheadFocus
                  .replace("{period}", focusLabel)
                  .replace("{count}", String(focusedRows?.length ?? 0))}
                {focus?.pinned ? ` · ${copy.boughtAheadPinned}` : ""}
              </p>
            ) : null}
          </div>
          <p className="text-sm text-ink-muted leading-relaxed text-pretty m-0">
            {linked ? copy.boughtAheadNoteLinked : copy.boughtAheadNote}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0" data-report-skip="">
          <TableRefreshButton
            label={common.refresh}
            busyLabel={common.refreshing}
            busy={loading}
            onClick={() => void reload()}
          />
          {(focusedRows?.length ?? 0) > 0 ? (
            <>
              <TableFilterControl prefs={prefs} labels={messages.tablePrefs} />
              <TablePrefsControl prefs={prefs} labels={messages.tablePrefs} />
            </>
          ) : null}
        </div>
      </div>

      <PrefsTable
        prefs={prefs}
        rows={displayRows}
        getRowKey={(row) => row.key}
        renderCell={renderCell}
        getRowClassName={(row) => {
          const chartMatch =
            Boolean(focus?.itemId) &&
            row.itemId === focus?.itemId &&
            (!focus.siteCode || row.site === focus.siteCode);
          const intoFocus = linked && row.laterStart === focus?.periodStart;
          return [
            "vp-bought-ahead__row",
            intoFocus ? "vp-bought-ahead__row--into-focus" : "",
            chartMatch ? "vp-bought-ahead__row--chart-match" : "",
          ]
            .filter(Boolean)
            .join(" ");
        }}
        cellClassName={(column) =>
          column.id === "increase" || column.id === "money"
            ? "text-right tabular-nums whitespace-nowrap"
            : undefined
        }
        headerClassName={(column) =>
          column.id === "increase" || column.id === "money" ? "text-right" : undefined
        }
        loading={loading && rows == null}
        loadingLabel={
          <p className="text-sm text-ink-muted" role="status" data-report-pending="true">
            {copy.loading}
          </p>
        }
        empty={
          <p className="text-sm text-ink-muted py-2" role="status">
            {linked ? copy.boughtAheadEmptyFocus.replace("{period}", focusLabel ?? "") : copy.empty}
          </p>
        }
        pagination={
          printing || sortedRows.length === 0
            ? null
            : {
                labels: messages.tablePagination,
                pageIndex: paging.pageIndex,
                pageCount: paging.pageCount,
                total: paging.total,
                pageSize: paging.pageSize,
                onPageChange: paging.setPageIndex,
              }
        }
      />
    </section>
  );
}
