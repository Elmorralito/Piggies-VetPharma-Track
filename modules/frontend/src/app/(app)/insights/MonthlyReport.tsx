"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { withIdempotency } from "@papita/web-core";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { CsvExportIcon, ExcelExportIcon } from "@/components/icons/ExportIcons";
import {
  TablePagination,
  TablePrefsControl,
  TableSortHeader,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { hasPermission } from "@/lib/acl";
import { apiFetch } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { downloadInsightsCsv } from "@/lib/insightsAdmin";
import { getInventoryItems } from "@/lib/referenceData";
import { buildMonthlyPurchasesSheet } from "@/lib/monthlyPurchasesSheet";
import { mergeMonthlyProducts, type MonthlyProduct } from "@/lib/monthlyProducts";
import { downloadExcel } from "@/lib/tabularDownload";

import { isPrintingDashboard, subscribePrintingDashboard } from "./dashboardConfig";

type Body = { meta: { start: string; end: string }; months: string[]; products: MonthlyProduct[] };

type Metric = "money" | "quantity" | "lines" | "combined";
type FigureMetric = Exclude<Metric, "combined">;

/** One month's figure for a product: money is a total per currency, the others are a single number. */
type Figure = Map<string, number>;

const NO_CURRENCY = "";
const cell = "px-2.5 sm:px-3 py-2.5";
const numCell = `${cell} text-right tabular-nums align-top`;

function tagOf(locale: string): string {
  return locale === "es_LATAM" ? "es-CO" : "en-US";
}

function localIso(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function defaultRange(): { from: string; to: string } {
  const today = new Date();
  return { from: localIso(new Date(today.getFullYear(), today.getMonth() - 5, 1)), to: localIso(today) };
}

function figureOf(cellValue: MonthlyProduct["cells"][number], metric: FigureMetric): Figure {
  if (metric === "lines") return new Map([[NO_CURRENCY, cellValue.lines]]);
  if (metric === "quantity") {
    const parts = (cellValue.quantities ?? []).filter((part) => Number(part.quantity));
    if (parts.length === 0) return new Map();
    if (parts.length === 1) return new Map([[NO_CURRENCY, Number(parts[0].quantity) || 0]]);
    return new Map(parts.map((part) => [part.uom, Number(part.quantity) || 0]));
  }
  return new Map((cellValue.money ?? []).map((row) => [row.currency, Number(row.amount) || 0]));
}

function addFigure(total: Figure, figure: Figure) {
  for (const [key, value] of figure) total.set(key, (total.get(key) ?? 0) + value);
}

function mergeMonthlyCells(cells: MonthlyProduct["cells"]): MonthlyProduct["cells"][number] {
  let lines = 0;
  const money = new Map<string, number>();
  const quantities = new Map<string, { uom: string; quantity: number }>();
  for (const cell of cells) {
    lines += cell.lines;
    for (const row of cell.money ?? []) {
      money.set(row.currency, (money.get(row.currency) ?? 0) + (Number(row.amount) || 0));
    }
    for (const part of cell.quantities ?? []) {
      const qty = Number(part.quantity) || 0;
      if (!part.uom.trim() || qty === 0) continue;
      const key = part.uom.trim().toLowerCase();
      const current = quantities.get(key);
      if (current) current.quantity += qty;
      else quantities.set(key, { uom: part.uom.trim(), quantity: qty });
    }
  }
  return {
    lines,
    quantity: "0",
    money: [...money.entries()].map(([currency, amount]) => ({ currency, amount: String(amount) })),
    quantities: [...quantities.values()].map((part) => ({ uom: part.uom, quantity: String(part.quantity) })),
  };
}

type Change = { kind: "new" | "up" | "down" | "flat"; pct: number | null };

function changeOf(current: number, previous: number): Change {
  if (Math.abs(current - previous) < 1e-9) return { kind: "flat", pct: null };
  if (previous <= 1e-9) return { kind: "new", pct: null };
  const pct = ((current - previous) / previous) * 100;
  return { kind: pct > 0 ? "up" : "down", pct };
}

function monthLabel(iso: string, locale: string): string {
  const [year, month] = iso.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, 1)).toLocaleDateString(tagOf(locale), {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

function isOpenMonth(iso: string): boolean {
  const [year, month] = iso.split("-").map(Number);
  const end = localIso(new Date(year, month, 0));
  return end >= localIso(new Date());
}

export function MonthlyReport() {
  const copy = useMessages().insights;
  const { locale } = useLocale();
  const search = useSearchParams();
  const [body, setBody] = useState<Body | null>(null);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [metric, setMetric] = useState<Metric>("money");
  const [needle, setNeedle] = useState("");
  const [hideEmpty, setHideEmpty] = useState(false);
  const [tagsByItemId, setTagsByItemId] = useState<Map<string, string[]>>(new Map());

  const site = search.get("site_id") ?? "";
  const itemClass = search.get("item_class") ?? "";
  const from = search.get("from") ?? "";
  const to = search.get("to") ?? "";

  useEffect(() => {
    let live = true;
    setBody(null);
    setError(null);
    const range = from && to ? { from, to } : defaultRange();
    const params: Record<string, string> = { ...range };
    if (site) params.site_id = site;
    if (itemClass) params.item_class = itemClass;
    apiFetch<Body>("insights/purchasing/monthly", { searchParams: params })
      .then((found) => {
        if (live) setBody(found);
      })
      .catch((err: unknown) => {
        if (!live) return;
        if (err instanceof ApiClientError && err.errorCode === "INSIGHTS_RANGE_TOO_LARGE") {
          setError({ title: copy.rangeTitle, guidance: copy.rangeTooLarge });
        } else if (err instanceof ApiClientError && err.status === 403) {
          setError({ title: copy.forbiddenTitle, guidance: copy.forbidden });
        } else {
          setError({ title: copy.loadFailedTitle, guidance: err instanceof Error ? err.message : copy.empty });
        }
      });
    return () => {
      live = false;
    };
    // copy is locale catalog; refetch only when filters change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [site, itemClass, from, to]);

  useEffect(() => {
    let live = true;
    getInventoryItems()
      .then((items) => {
        if (!live) return;
        const map = new Map<string, string[]>();
        for (const item of items) map.set(item.id, item.tags ?? []);
        setTagsByItemId(map);
      })
      .catch(() => {
        if (live) setTagsByItemId(new Map());
      });
    return () => {
      live = false;
    };
  }, []);

  const complete = useSyncExternalStore(subscribePrintingDashboard, isPrintingDashboard, () => false);
  const { auth } = useSelectedBin();
  const messages = useMessages();
  const months = useMemo(() => body?.months ?? [], [body]);
  const columns = useMemo<TableColumnDef[]>(
    () => [
      { id: "product", label: copy.product },
      ...months.map((month) => ({ id: `m:${month}`, label: monthLabel(month, locale) })),
      { id: "total", label: copy.monthlyTotal },
    ],
    [copy, locale, months],
  );
  const prefs = useTablePrefs("insights.monthlyPurchases", columns, { userId: auth?.user_id });

  const products = useMemo(() => mergeMonthlyProducts(body?.products ?? []), [body]);
  const filtered = useMemo(() => {
    const term = needle.trim().toLowerCase();
    return products
      .map((product) => ({
        product,
        figures: product.cells.map((value) => figureOf(value, metric === "combined" ? "money" : metric)),
        bought: product.cells.some((value) => value.lines > 0),
      }))
      .filter(
        (row) =>
          (!hideEmpty || row.bought) &&
          (!term ||
            `${row.product.item_code} ${row.product.item_name} ${(tagsByItemId.get(row.product.item_id) ?? []).join(" ")}`
              .toLowerCase()
              .includes(term)),
      );
  }, [products, metric, needle, hideEmpty, tagsByItemId]);

  const sortRows = prefs.sortRows;
  const rows = useMemo(() => {
    const worth = (figure: Figure) => [...figure.values()].reduce((all, value) => all + value, 0);
    return sortRows(filtered, (row, columnId) => {
      if (columnId === "product") return row.product.item_code;
      if (columnId === "total") return row.figures.reduce((all, figure) => all + worth(figure), 0);
      const index = months.indexOf(columnId.slice(2));
      return index >= 0 ? worth(row.figures[index]) : 0;
    });
  }, [filtered, months, sortRows]);
  const paging = usePagedList(rows, prefs.pageSize);

  const totals = useMemo(() => {
    if (!body) return [];
    return body.months.map((_, index) => {
      const total: Figure = new Map();
      for (const row of rows) addFigure(total, row.figures[index]);
      return total;
    });
  }, [body, rows]);

  const combinedTotals = useMemo(() => {
    if (metric !== "combined") return null;
    return months.map((_, index) => {
      const money: Figure = new Map();
      const quantity: Figure = new Map();
      const lines: Figure = new Map();
      for (const row of rows) {
        const cell = row.product.cells[index];
        if (!cell) continue;
        addFigure(money, figureOf(cell, "money"));
        addFigure(quantity, figureOf(cell, "quantity"));
        addFigure(lines, figureOf(cell, "lines"));
      }
      return { money, quantity, lines };
    });
  }, [metric, months, rows]);

  if (error) return <ErrorPanel title={error.title} guidance={error.guidance} />;
  if (!body) {
    return (
      <p className="text-sm text-ink-muted" role="status" data-report-pending="true">
        {copy.loading}
      </p>
    );
  }

  const tag = tagOf(locale);
  const format = (key: string, value: number, kind: FigureMetric = metric === "combined" ? "money" : metric): string => {
    if (kind === "money") {
      return new Intl.NumberFormat(tag, { style: "currency", currency: key, maximumFractionDigits: 0 })
        .format(value)
        .replaceAll(" ", "\u00a0");
    }
    return new Intl.NumberFormat(tag, { maximumFractionDigits: kind === "lines" ? 0 : 2 }).format(value);
  };

  const renderChange = (current: number, previous: number | undefined) => {
    if (previous === undefined) return null;
    const change = changeOf(current, previous);
    if (change.kind === "flat") return null;
    if (change.kind === "new") {
      return (
        <span className="vp-monthly-delta vp-monthly-delta--new" title={copy.monthlyNew}>
          {copy.monthlyNew}
        </span>
      );
    }
    const pct = new Intl.NumberFormat(tag, {
      maximumFractionDigits: 0,
      signDisplay: "exceptZero",
    }).format(change.pct ?? 0);
    return (
      <span
        className={`vp-monthly-delta ${change.kind === "up" ? "vp-monthly-delta--up" : "vp-monthly-delta--down"}`}
      >
        {change.kind === "up" ? "▲" : "▼"} {pct}%
      </span>
    );
  };

  const renderFigure = (
    figure: Figure,
    before: Figure | undefined,
    uom: string | null,
    kind: FigureMetric = metric === "combined" ? "money" : metric,
  ) => {
    const keys = [...new Set([...figure.keys(), ...(before ? before.keys() : [])])].sort();
    if (keys.length === 0) return <span className="text-ink-muted">—</span>;
    return keys.map((key) => {
      const value = figure.get(key) ?? 0;
      return (
        <span key={key || "n"} className="block">
          {value === 0 ? <span className="text-ink-muted">—</span> : format(key, value, kind)}
          {value !== 0 && kind === "quantity" && (key || uom) ? (
            <span className="text-ink-muted"> {key || uom}</span>
          ) : null}
          {kind === "money" || kind === "lines" ? renderChange(value, before ? (before.get(key) ?? 0) : undefined) : null}
        </span>
      );
    });
  };

  const renderCombinedCell = (
    cell: MonthlyProduct["cells"][number],
    before: MonthlyProduct["cells"][number] | undefined,
    uom: string,
  ) => {
    const blocks: { kind: FigureMetric; label: string }[] = [
      { kind: "lines", label: copy.monthlyLines },
      { kind: "quantity", label: copy.monthlyQuantity },
      { kind: "money", label: copy.monthlyMoney },
    ];
    const empty =
      cell.lines === 0 &&
      !(cell.quantities ?? []).some((part) => Number(part.quantity)) &&
      !(cell.money ?? []).some((part) => Number(part.amount));
    if (empty) return <span className="text-ink-muted">—</span>;
    return (
      <div className="vp-monthly-combined space-y-1.5 text-right">
        {blocks.map(({ kind, label }) => (
          <div key={kind} className="space-y-0.5">
            <span className="block text-[0.6875rem] font-medium uppercase tracking-wide text-ink-muted">{label}</span>
            {renderFigure(
              figureOf(cell, kind),
              before ? figureOf(before, kind) : undefined,
              uom,
              kind,
            )}
          </div>
        ))}
      </div>
    );
  };

  const metrics: [Metric, string][] = [
    ["combined", copy.monthlyCombined],
    ["money", copy.monthlyMoney],
    ["quantity", copy.monthlyQuantity],
    ["lines", copy.monthlyLines],
  ];

  const downloadSheet = () =>
    buildMonthlyPurchasesSheet({
      metric,
      months,
      monthLabels: months.map((month) => monthLabel(month, locale)),
      rows: rows.map(({ product, figures }) => ({
        item_code: product.item_code,
        item_name: product.item_name,
        quantity_uom: product.quantity_uom,
        figures,
        combined: product.cells.map((cell) => ({
          lines: cell.lines,
          quantity: (cell.quantities ?? []).reduce((sum, part) => sum + (Number(part.quantity) || 0), 0),
          money: (cell.money ?? []).reduce((sum, part) => sum + (Number(part.amount) || 0), 0),
        })),
      })),
      copy: {
        code: copy.monthlyCode,
        product: copy.product,
        uom: copy.monthlyUom,
        total: copy.monthlyTotal,
        allProducts: copy.monthlyAllProducts,
        title: copy.monthlyTitle,
        purchases: copy.monthlyLines,
        quantity: copy.monthlyQuantity,
        money: copy.monthlyMoney,
      },
    });

  const fileStem = () => {
    const day = localIso(new Date());
    const metricSlug =
      metric === "combined"
        ? "all"
        : metric === "money"
          ? "money"
          : metric === "quantity"
            ? "qty"
            : "lines";
    const prefix = locale === "es_LATAM" ? "compras-mes-a-mes" : "purchases-monthly";
    return `${prefix}-${metricSlug}-${day}`;
  };

  return (
    <section className="space-y-3 min-w-0">
      <div className="space-y-1">
        <h3 className="text-lg font-semibold tracking-tight text-ink">{copy.monthlyTitle}</h3>
        <p className="text-sm text-ink-muted">{copy.monthlyNote}</p>
      </div>

      <div className="vp-print-hide flex flex-wrap items-end gap-x-4 gap-y-3 text-sm">
        <div role="group" aria-label={copy.monthlyShow} className="flex border border-line">
          {metrics.map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={metric === value}
              onClick={() => setMetric(value)}
              className={`min-h-10 px-3.5 py-2 text-sm ${
                metric === value ? "bg-teal-soft text-teal-deep font-semibold" : "text-ink hover:bg-teal-soft/50"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="space-y-1 sm:w-64">
          <span className="block font-medium">{copy.monthlySearch}</span>
          <input
            type="search"
            value={needle}
            placeholder={copy.monthlySearchHint}
            onChange={(event) => setNeedle(event.target.value)}
            className="vp-input w-full min-h-10 px-2.5 py-2 text-base sm:text-sm"
          />
        </label>
        <label className="flex min-h-10 items-center gap-2">
          <input type="checkbox" checked={hideEmpty} onChange={(event) => setHideEmpty(event.target.checked)} />
          <span>{copy.monthlyHideEmpty}</span>
        </label>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-ink-muted" role="status">
          {copy.monthlyCount.replace("{n}", String(rows.length)).replace("{total}", String(products.length))}
        </p>
        <div className="vp-print-hide flex flex-wrap items-center gap-2">
          {rows.length > 0 && hasPermission(auth, "insights.export") ? (
            <div
              role="group"
              aria-label={copy.monthlyDownload}
              title={copy.monthlyDownloadHelp}
              className="vp-monthly-export"
            >
              <button
                type="button"
                className="vp-monthly-export__btn"
                onClick={() =>
                  void withIdempotency((idempotencyKey) =>
                    downloadInsightsCsv("insights/purchasing/monthly/export", search.toString(), idempotencyKey),
                  )
                }
              >
                <CsvExportIcon className="size-4 shrink-0" />
                <span>{copy.monthlyDownloadCsv}</span>
              </button>
              <button
                type="button"
                className="vp-monthly-export__btn"
                onClick={() => downloadExcel(downloadSheet(), `${fileStem()}.xls`)}
              >
                <ExcelExportIcon className="size-4 shrink-0" />
                <span>{copy.monthlyDownloadExcel}</span>
              </button>
            </div>
          ) : null}
          <TablePrefsControl prefs={prefs} labels={messages.tablePrefs} />
        </div>
      </div>

      {rows.length === 0 ? (
        <p className="text-sm text-ink-muted py-2" role="status">
          {copy.monthlyEmpty}
        </p>
      ) : (
        <div className="vp-monthly-table overflow-x-auto border border-line/70 rounded-sm">
          <table className="w-full text-sm vp-list [content-visibility:auto]">
            <thead className="vp-monthly-table__head text-left">
              <tr>
                {prefs.visibleColumns.map((col) => {
                  const month = col.id.startsWith("m:") ? col.id.slice(2) : null;
                  const open = month ? isOpenMonth(month) : false;
                  return (
                    <th
                      key={col.id}
                      scope="col"
                      className={`${cell} font-medium ${col.id === "product" ? "" : "text-right whitespace-nowrap"} ${
                        month ? (open ? "vp-monthly-col--open" : "vp-monthly-col--closed") : ""
                      }`}
                    >
                      <TableSortHeader
                        label={col.label}
                        columnId={col.id}
                        sort={prefs.sort}
                        sortable
                        onCycle={prefs.cycleSort}
                      />
                      {month ? (
                        <span
                          className={`vp-monthly-cut ${open ? "vp-monthly-cut--open" : "vp-monthly-cut--closed"}`}
                        >
                          {open ? copy.cutOpen : copy.cutClosed}
                        </span>
                      ) : null}
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {(complete ? rows : paging.pageRows).map(({ product, figures }) => {
                const sum: Figure = new Map();
                for (const figure of figures) addFigure(sum, figure);
                return (
                  <tr key={product.item_id} className="align-top vp-monthly-row">
                    {prefs.visibleColumns.map((col) => {
                      if (col.id === "product") {
                        return (
                          <td key={col.id} className={cell}>
                            <Link
                              href={`/catalog/items/${product.item_id}`}
                              className="underline underline-offset-2 text-teal hover:text-teal-deep"
                            >
                              {product.item_code}
                            </Link>
                            <span className="block text-xs text-ink-muted break-words">{product.item_name}</span>
                          </td>
                        );
                      }
                      if (col.id === "total") {
                        return (
                          <td key={col.id} className={`${numCell} font-medium`}>
                            {metric === "combined" ? (
                              renderCombinedCell(mergeMonthlyCells(product.cells), undefined, product.quantity_uom)
                            ) : (
                              renderFigure(sum, undefined, product.quantity_uom)
                            )}
                          </td>
                        );
                      }
                      const index = months.indexOf(col.id.slice(2));
                      if (index < 0) return null;
                      const monthCell = product.cells[index];
                      const prevMonthCell = index > 0 ? product.cells[index - 1] : undefined;
                      return (
                        <td key={col.id} className={numCell}>
                          {metric === "combined" ? (
                            renderCombinedCell(monthCell, prevMonthCell, product.quantity_uom)
                          ) : (
                            renderFigure(figures[index], index > 0 ? figures[index - 1] : undefined, product.quantity_uom)
                          )}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
            {metric === "quantity" ? null : (
              <tfoot className="bg-surface-sunken">
                <tr className="align-top font-medium">
                  {prefs.visibleColumns.map((col) => {
                    if (col.id === "product") {
                      return (
                        <th key={col.id} scope="row" className={`${cell} text-left`}>
                          {copy.monthlyAllProducts}
                        </th>
                      );
                    }
                    if (col.id === "total") {
                      if (metric === "combined" && combinedTotals) {
                        const grand = combinedTotals.reduce(
                          (acc, bucket) => {
                            addFigure(acc.money, bucket.money);
                            addFigure(acc.quantity, bucket.quantity);
                            addFigure(acc.lines, bucket.lines);
                            return acc;
                          },
                          { money: new Map() as Figure, quantity: new Map() as Figure, lines: new Map() as Figure },
                        );
                        return (
                          <td key={col.id} className={numCell}>
                            <div className="vp-monthly-combined space-y-1.5 text-right">
                              {(
                                [
                                  ["lines", copy.monthlyLines, grand.lines],
                                  ["quantity", copy.monthlyQuantity, grand.quantity],
                                  ["money", copy.monthlyMoney, grand.money],
                                ] as const
                              ).map(([kind, label, figure]) => (
                                <div key={kind} className="space-y-0.5">
                                  <span className="block text-[0.6875rem] font-medium uppercase tracking-wide text-ink-muted">
                                    {label}
                                  </span>
                                  {renderFigure(figure, undefined, null, kind)}
                                </div>
                              ))}
                            </div>
                          </td>
                        );
                      }
                      return (
                        <td key={col.id} className={numCell}>
                          {renderFigure(
                            totals.reduce((all, figure) => {
                              addFigure(all, figure);
                              return all;
                            }, new Map() as Figure),
                            undefined,
                            null,
                          )}
                        </td>
                      );
                    }
                    const index = months.indexOf(col.id.slice(2));
                    if (index < 0) return null;
                    if (metric === "combined" && combinedTotals) {
                      const bucket = combinedTotals[index];
                      const prev = index > 0 ? combinedTotals[index - 1] : undefined;
                      return (
                        <td key={col.id} className={numCell}>
                          <div className="vp-monthly-combined space-y-1.5 text-right">
                            {(
                              [
                                ["lines", copy.monthlyLines, bucket.lines, prev?.lines],
                                ["quantity", copy.monthlyQuantity, bucket.quantity, prev?.quantity],
                                ["money", copy.monthlyMoney, bucket.money, prev?.money],
                              ] as const
                            ).map(([kind, label, figure, before]) => (
                              <div key={kind} className="space-y-0.5">
                                <span className="block text-[0.6875rem] font-medium uppercase tracking-wide text-ink-muted">
                                  {label}
                                </span>
                                {renderFigure(figure, before, null, kind)}
                              </div>
                            ))}
                          </div>
                        </td>
                      );
                    }
                    return (
                      <td key={col.id} className={numCell}>
                        {renderFigure(totals[index], index > 0 ? totals[index - 1] : undefined, null)}
                      </td>
                    );
                  })}
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      )}
      {rows.length > 0 && !complete ? (
        <div className="vp-print-hide">
          <TablePagination
            labels={messages.tablePagination}
            pageIndex={paging.pageIndex}
            pageCount={paging.pageCount}
            total={paging.total}
            pageSize={paging.pageSize}
            onPageChange={paging.setPageIndex}
          />
        </div>
      ) : null}
    </section>
  );
}
