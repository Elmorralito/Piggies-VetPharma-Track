"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";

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
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import type { MessageCatalog } from "@/i18n/messages/en_US";
import { apiFetch } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { getInsightsDisplayConfig } from "@/lib/insightsAdmin";
import { insightLinkAllowed } from "@/lib/modules";

import { BoughtAheadReport } from "./BoughtAheadReport";
import { isPrintingDashboard, subscribePrintingDashboard } from "./dashboardConfig";

type Copy = MessageCatalog["insights"];

type Money = { currency: string; amount: string; previous?: string };
type Group = { key: string; code: string; name: string };
type Place = {
  item_code: string;
  item_name: string;
  site_code: string;
  site_id: string;
  item_id: string;
  quantity_uom: string;
};

type Meta = {
  cost_visible: boolean;
  scope: { mode: string; sites: number | null };
  notes: string[];
};

type CoverRow = { place: Place; cover_days: string | null; status: string };

type PurchaseLine = {
  line_id: string;
  purchase_order_id: string;
  po_number: string;
  line_number: number;
  item_id: string;
  item_code: string;
  item_name: string;
  quantity_uom: string;
  site_code: string;
  supplier_code: string;
  supplier_name: string;
  ordered_qty: string;
  received_qty: string;
  consumed_qty: string;
  wasted_qty: string;
  on_hand_qty: string;
  currency?: string;
  overbuy: boolean;
  over_cost: boolean;
  opportunities: string[];
  opportunity_value?: Money[];
  movements?: number;
  use_status?: "consumed" | "partial" | "none" | "pending" | null;
};

type Overview = {
  meta: Meta;
  received: { movements: number; money?: Money[] };
  consumed: { movements: number; money?: Money[] };
  excess: { places: number; at_risk_places: number; stock_out_places: number; value?: Money[] };
  waste: { movements: number; money?: Money[] };
  top_overbought: CoverRow[];
  top_at_risk: CoverRow[];
  comparisons: PurchaseLine[];
  comparison_total: number;
  turnover?: { currency: string; ratio: string; samples: number }[];
  reported?: {
    currency: string;
    received: { amount?: string; unconverted: string[] };
    consumed: { amount?: string; unconverted: string[] };
    waste: { amount?: string; unconverted: string[] };
  };
};

type Purchasing = {
  meta: Meta;
  committed: { total: Money[]; movements: number };
  received: { total: Money[]; movements: number };
  ppv: { group: Group; currency: string; variance: string; flagged: boolean }[];
  comparisons: PurchaseLine[];
  comparison_total: number;
};

type Stock = {
  meta: Meta;
  places: number;
  inventory_value?: Money[];
  rows: (CoverRow & { on_hand: string })[];
};

type Waste = {
  meta: Meta;
  movements: number;
  total?: Money[];
  rates?: { currency: string; rate_pct: string | null; above_target: boolean }[];
  groups: { group: Group; movements: number; reasons: { reason_code: string }[] }[];
};

type Expiry = {
  meta: Meta;
  buckets: { up_to_days: number; lots: number; money?: Money[] }[];
  expired: { lots: number; money?: Money[] };
  no_expiry_lots: number;
  lots: { lot_code: string; days_left: number; status: string; quantity: string; place: Place }[];
};

type Body = Overview & Purchasing & Stock & Waste & Expiry;

export type InsightsKind = "overview" | "purchasing" | "stock" | "waste" | "expiry";

const PATH: Record<InsightsKind, string> = {
  overview: "insights/overview",
  purchasing: "insights/purchasing",
  stock: "insights/stock",
  waste: "insights/waste",
  expiry: "insights/expiry",
};

/** The groupings each read accepts. Anything else is refused with a 422, so it is never sent. */
export const GROUP_BY_BY_KIND: Record<InsightsKind | "monthly", readonly string[]> = {
  overview: [],
  purchasing: ["site", "item", "supplier"],
  stock: ["site", "barn", "stage", "item"],
  waste: ["site", "barn", "stage", "item", "supplier"],
  expiry: [],
  monthly: [],
};

const STOCK_ROWS = 40;
const EXPIRY_ROWS = 30;

function tagOf(locale: string): string {
  return locale === "es_LATAM" ? "es-CO" : "en-US";
}

function money(rows: Money[] | undefined, locale: string): string {
  if (!rows || rows.length === 0) return "—";
  return rows
    .map((row) =>
      new Intl.NumberFormat(tagOf(locale), {
        style: "currency",
        currency: row.currency,
        maximumFractionDigits: 0,
      }).format(Number(row.amount)).replaceAll(" ", "\u00a0"),
    )
    .join("\u00a0· ");
}

function num(value: string | number | null, locale: string, digits = 0): string {
  if (value == null) return "—";
  return new Intl.NumberFormat(tagOf(locale), { maximumFractionDigits: digits }).format(Number(value));
}

/** Templates are "singular|plural"; a template without "|" is used for every count. */
function countOf(template: string, n: number, locale: string): string {
  const [one, other = one] = template.split("|");
  const form = new Intl.PluralRules(tagOf(locale)).select(n) === "one" ? one : other;
  return form.replace("{n}", num(n, locale));
}

const TONE: Record<string, string> = {
  ok: "text-ink-muted",
  excess: "text-teal-deep",
  at_risk: "text-warn",
  stock_out: "text-block",
  expired: "text-block",
  expiring: "text-warn",
};

function statusLabel(status: string, copy: Copy): string {
  const labels: Record<string, string> = {
    ok: copy.statusOk,
    excess: copy.excess,
    at_risk: copy.atRisk,
    stock_out: copy.stockOut,
    expired: copy.statusExpired,
    expiring: copy.statusExpiring,
  };
  return labels[status] ?? status;
}

function Status({ status, copy }: { status: string; copy: Copy }) {
  return (
    <span className={`font-medium whitespace-nowrap ${TONE[status] ?? "text-ink"}`}>{statusLabel(status, copy)}</span>
  );
}

function paramsOf(search: URLSearchParams, kind: InsightsKind): Record<string, string> {
  const out: Record<string, string> = {};
  for (const key of [
    "site_id",
    "barn_id",
    "stage_id",
    "item_class",
    "item_id",
    "supplier_id",
    "from",
    "to",
    "currency",
    "bucket",
    "cover_min_days",
    "cover_max_days",
    "cover_basis",
  ]) {
    const value = search.get(key);
    if (value) out[key] = value;
  }
  const group = search.get("group_by");
  if (group && GROUP_BY_BY_KIND[kind].includes(group)) out.group_by = group;
  if (kind === "overview" || kind === "purchasing") out.limit = "500";
  return out;
}

const cell = "px-2.5 sm:px-3 py-2.5";
const numCell = `${cell} text-right tabular-nums whitespace-nowrap`;
const moneyCell = `${cell} text-right tabular-nums text-pretty`;

function DataTable({ head, numeric = [], children }: { head: string[]; numeric?: number[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto border border-line/70 rounded-sm">
      <table className="w-full text-sm">
        <thead className="bg-surface-sunken text-left">
          <tr>
            {head.map((label, index) => (
              <th key={`${label}-${index}`} scope="col" className={`${cell} font-medium ${numeric.includes(index) ? "text-right" : ""}`}>
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">{children}</tbody>
      </table>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2.5 min-w-0">
      <h3 className="text-lg font-semibold tracking-tight text-ink">{title}</h3>
      {children}
    </section>
  );
}

function ProductCell({ place }: { place: Place }) {
  return (
    <td className={cell}>
      <Link
        href={`/catalog/items/${place.item_id}`}
        className="underline underline-offset-2 text-teal hover:text-teal-deep"
      >
        {place.item_code}
      </Link>
      <span className="block text-xs text-ink-muted break-words">{place.item_name}</span>
    </td>
  );
}

function Empty({ copy }: { copy: Copy }) {
  return (
    <p className="text-sm text-ink-muted py-2" role="status">
      {copy.empty}
    </p>
  );
}

export function InsightsView({ kind, complete: showAll = false }: { kind: InsightsKind; complete?: boolean }) {
  const printing = useSyncExternalStore(subscribePrintingDashboard, isPrintingDashboard, () => false);
  const complete = showAll || printing;
  const t = useMessages();
  const copy = t.insights;
  const { locale } = useLocale();
  const search = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const [body, setBody] = useState<Body | null>(null);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);
  const [moduleOff, setModuleOff] = useState(false);

  useEffect(() => {
    let live = true;
    setError(null);
    setModuleOff(false);
    setBody(null);
    apiFetch<Body>(PATH[kind], { searchParams: paramsOf(search, kind) })
      .then((found) => {
        if (live) setBody(found);
      })
      .catch((err: unknown) => {
        if (!live) return;
        if (err instanceof ApiClientError && err.errorCode === "INSIGHTS_FEATURE_DISABLED") {
          // A report behind a switched-off module is hidden, not reported as a failure.
          setModuleOff(true);
          if (pathname.startsWith(`/insights/${kind}`)) router.replace("/insights/purchasing");
        } else if (err instanceof ApiClientError && err.errorCode === "INSIGHTS_RANGE_TOO_LARGE") {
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
  }, [kind, search, copy, pathname, router]);

  if (moduleOff) return null;
  if (error) return <ErrorPanel title={error.title} guidance={error.guidance} />;
  if (!body) {
    return (
      <p className="text-sm text-ink-muted" role="status" data-report-pending="true">
        {copy.loading}
      </p>
    );
  }

  const scopeName =
    body.meta.scope.mode === "tenant"
      ? copy.scopeTenant
      : body.meta.scope.mode === "restricted"
        ? copy.scopeRestricted
        : copy.scopeInherit;
  const scopeSites = body.meta.scope.sites == null ? "" : ` · ${countOf(copy.sitesCount, body.meta.scope.sites, locale)}`;

  return (
    <div className="space-y-6">
      <p className="text-sm text-ink-muted">
        {copy.scopeLine}: <span className="text-ink">{scopeName}</span>
        {scopeSites}
        {body.meta.cost_visible ? null : <span className="vp-inline-warn"> · {copy.costHidden}</span>}
      </p>
      {body.meta.notes?.includes("consumption_follows_receipts") ? (
        <p className="text-sm text-ink">{copy.consumedFollowsReceipts}</p>
      ) : null}
      {kind === "overview" ? <OverviewBody body={body} locale={locale} copy={copy} complete={complete} /> : null}
      {kind === "purchasing" ? <PurchasingBody body={body} locale={locale} copy={copy} complete={complete} /> : null}
      {kind === "stock" ? <StockBody body={body} locale={locale} copy={copy} complete={complete} /> : null}
      {kind === "waste" ? <WasteBody body={body} locale={locale} copy={copy} /> : null}
      {kind === "expiry" ? <ExpiryBody body={body} locale={locale} copy={copy} complete={complete} /> : null}
    </div>
  );
}

type BodyProps<T> = { body: T; locale: string; copy: Copy };

function FigureRows({ rows }: { rows: [string, string, string][] }) {
  return (
    <>
      {rows.map(([label, value, count]) => (
        <tr key={label}>
          <th scope="row" className={`${cell} text-left font-medium`}>
            {label}
          </th>
          <td className={moneyCell}>{value}</td>
          <td className={`${numCell} text-ink-muted`}>{count}</td>
        </tr>
      ))}
    </>
  );
}

const OPPORTUNITY: Record<string, keyof Copy> = {
  buy_less: "opportunityBuyLess",
  renegotiate: "opportunityRenegotiate",
  use_before_expiry: "opportunityUseBeforeExpiry",
  reduce_waste: "opportunityReduceWaste",
};

const USE_STATUS: Record<string, { key: keyof Copy; tone: string }> = {
  consumed: { key: "useConsumed", tone: "text-teal-deep" },
  partial: { key: "usePartial", tone: "text-ink" },
  none: { key: "useNone", tone: "text-warn" },
  pending: { key: "usePending", tone: "text-ink-muted" },
};

const USE_RANK: Record<string, number> = { pending: 0, none: 1, partial: 2, consumed: 3 };

function reasonsOf(row: PurchaseLine, copy: Copy): string[] {
  return [
    row.overbuy ? copy.overbuy : null,
    row.over_cost ? copy.overCost : null,
    ...row.opportunities.map((code) => {
      const key = OPPORTUNITY[code];
      return key ? copy[key] : code;
    }),
  ].filter((label): label is string => Boolean(label));
}

function PurchaseComparisonTable({
  rows,
  total,
  locale,
  copy,
  consumeRecorded,
  complete = false,
}: {
  rows: PurchaseLine[];
  total: number;
  locale: string;
  copy: Copy;
  consumeRecorded: boolean;
  complete?: boolean;
}) {
  const messages = useMessages();
  const { auth, settings } = useSelectedBin();
  const canOpenPo = insightLinkAllowed("/procurement", auth, settings);
  const columns = useMemo<TableColumnDef[]>(
    () => [
      { id: "po", label: copy.purchaseOrder },
      { id: "product", label: copy.product },
      { id: "supplier", label: copy.supplier },
      { id: "site", label: copy.site },
      { id: "ordered", label: copy.ordered },
      { id: "received", label: copy.received },
      ...(consumeRecorded
        ? [
            { id: "consumed", label: copy.consumed },
            { id: "use", label: copy.useStatus },
          ]
        : []),
      { id: "waste", label: copy.waste },
      { id: "remaining", label: copy.remaining },
      { id: "movements", label: copy.purchaseMovements },
      { id: "opportunity", label: copy.opportunity },
    ],
    [consumeRecorded, copy],
  );
  const prefs = useTablePrefs("insights.purchaseLines", columns, { userId: auth?.user_id });
  const sortRows = prefs.sortRows;
  const sorted = useMemo(
    () =>
      sortRows(rows, (row, columnId) => {
        switch (columnId) {
          case "po":
            return `${row.po_number} ${String(row.line_number).padStart(4, "0")}`;
          case "product":
            return row.item_code;
          case "supplier":
            return row.supplier_name || row.supplier_code;
          case "site":
            return row.site_code;
          case "ordered":
            return Number(row.ordered_qty);
          case "received":
            return Number(row.received_qty);
          case "consumed":
            return Number(row.consumed_qty);
          case "use":
            return row.use_status ? (USE_RANK[row.use_status] ?? -1) : -1;
          case "waste":
            return Number(row.wasted_qty);
          case "remaining":
            return Number(row.on_hand_qty);
          case "movements":
            return row.movements ?? 0;
          case "opportunity":
            return reasonsOf(row, copy).length;
          default:
            return "";
        }
      }),
    [copy, rows, sortRows],
  );
  const paging = usePagedList(sorted, prefs.pageSize);
  const shown = complete ? sorted : paging.pageRows;
  const numeric = new Set(["ordered", "received", "consumed", "waste", "remaining", "movements"]);

  return (
    <section className="space-y-2.5 min-w-0">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="text-lg font-semibold tracking-tight text-ink">{copy.purchasesVersusUse}</h3>
        {rows.length > 0 ? (
          <span className="vp-print-hide">
            <TablePrefsControl prefs={prefs} labels={messages.tablePrefs} />
          </span>
        ) : null}
      </div>
      <p className="text-sm text-ink-muted">{copy.purchaseLineNote}</p>
      {rows.length === 0 ? (
        <p className="text-sm text-ink-muted py-2" role="status">
          {copy.purchaseLinesEmpty}
        </p>
      ) : (
        <>
          <div className="overflow-x-auto border border-line/70 rounded-sm">
            <table className="w-full text-sm">
              <thead className="bg-surface-sunken text-left">
                <tr>
                  {prefs.visibleColumns.map((col) => (
                    <th
                      key={col.id}
                      scope="col"
                      className={`${cell} font-medium ${numeric.has(col.id) ? "text-right" : ""}`}
                    >
                      <TableSortHeader
                        label={col.label}
                        columnId={col.id}
                        sort={prefs.sort}
                        sortable={col.sortable !== false}
                        onCycle={prefs.cycleSort}
                      />
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {shown.map((row) => {
                  const flagged = row.overbuy || row.over_cost;
                  const reasons = reasonsOf(row, copy);
                  return (
                    <tr key={row.line_id} className={`align-top ${flagged ? "bg-warn-soft" : ""}`}>
                      {prefs.visibleColumns.map((col) => {
                        switch (col.id) {
                          case "po":
                            return (
                              <td key={col.id} className={cell}>
                                {canOpenPo && row.purchase_order_id ? (
                                  <Link
                                    href={`/procurement?tab=orders&po_id=${encodeURIComponent(row.purchase_order_id)}`}
                                    className="underline underline-offset-2 text-teal hover:text-teal-deep break-all"
                                  >
                                    {row.po_number}
                                  </Link>
                                ) : (
                                  <span className="break-all">{row.po_number}</span>
                                )}
                                <span className="block text-xs text-ink-muted">#{row.line_number}</span>
                              </td>
                            );
                          case "product":
                            return (
                              <td key={col.id} className={cell}>
                                <Link
                                  href={`/catalog/items/${row.item_id}`}
                                  className="underline underline-offset-2 text-teal hover:text-teal-deep"
                                >
                                  {row.item_code}
                                </Link>
                                <span className="block text-xs text-ink-muted break-words">{row.item_name}</span>
                              </td>
                            );
                          case "supplier":
                            return (
                              <td key={col.id} className={cell}>
                                {row.supplier_name || row.supplier_code}
                              </td>
                            );
                          case "site":
                            return (
                              <td key={col.id} className={cell}>
                                {row.site_code}
                              </td>
                            );
                          case "ordered":
                            return <QtyCell key={col.id} value={row.ordered_qty} uom={row.quantity_uom} locale={locale} />;
                          case "received":
                            return <QtyCell key={col.id} value={row.received_qty} uom={row.quantity_uom} locale={locale} />;
                          case "consumed":
                            return <QtyCell key={col.id} value={row.consumed_qty} uom={row.quantity_uom} locale={locale} />;
                          case "use":
                            return (
                              <td key={col.id} className={`${cell} whitespace-nowrap`}>
                                {row.use_status && USE_STATUS[row.use_status] ? (
                                  <span className={`font-medium ${USE_STATUS[row.use_status].tone}`}>
                                    {copy[USE_STATUS[row.use_status].key] as string}
                                  </span>
                                ) : null}
                              </td>
                            );
                          case "waste":
                            return <QtyCell key={col.id} value={row.wasted_qty} uom={row.quantity_uom} locale={locale} />;
                          case "remaining":
                            return <QtyCell key={col.id} value={row.on_hand_qty} uom={row.quantity_uom} locale={locale} />;
                          case "movements":
                            return (
                              <td key={col.id} className={numCell}>
                                {num(row.movements ?? 0, locale)}
                              </td>
                            );
                          default:
                            return (
                              <td key={col.id} className={cell}>
                                {reasons.length === 0 ? (
                                  <span className="text-ink-muted">{copy.statusOk}</span>
                                ) : (
                                  <span className={flagged ? "font-medium text-warn" : "text-ink"}>
                                    {reasons.join(" · ")}
                                    {row.opportunity_value ? ` · ${money(row.opportunity_value, locale)}` : ""}
                                  </span>
                                )}
                              </td>
                            );
                        }
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {complete ? null : (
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
          )}
          {total > rows.length ? (
            <p className="text-sm text-ink-muted">
              {copy.showingFirst.replace("{shown}", num(rows.length, locale)).replace("{total}", num(total, locale))}
            </p>
          ) : null}
        </>
      )}
    </section>
  );
}

function QtyCell({ value, uom, locale }: { value: string; uom: string; locale: string }) {
  return (
    <td className={numCell}>
      {num(value, locale, 2)} <span className="text-ink-muted">{uom}</span>
    </td>
  );
}

const DEFAULT_OVERVIEW_CARDS = [
  "received_spend",
  "consumed_cost",
  "excess_value",
  "waste",
  "expiring",
] as const;

function OverviewBody({ body, locale, copy, complete = false }: BodyProps<Overview> & { complete?: boolean }) {
  const moves = (n: number) => countOf(copy.movements, n, locale);
  const places = (n: number) => countOf(copy.places, n, locale);
  const [cards, setCards] = useState<string[]>([...DEFAULT_OVERVIEW_CARDS]);
  useEffect(() => {
    let live = true;
    getInsightsDisplayConfig()
      .then((display) => {
        if (live && display.insights_kpi_cards?.length) setCards(display.insights_kpi_cards);
      })
      .catch(() => {
        /* keep defaults */
      });
    return () => {
      live = false;
    };
  }, []);
  const show = (codes: string[]) => codes.some((code) => cards.includes(code));
  const figureRows: [string, string, string][] = [];
  if (show(["received_spend", "received_qty"])) {
    figureRows.push([copy.received, money(body.received.money, locale), moves(body.received.movements)]);
  }
  if (show(["consumed_cost", "consumed_qty"])) {
    figureRows.push([copy.consumed, money(body.consumed.money, locale), moves(body.consumed.movements)]);
  }
  if (show(["excess_value", "excess_cover"])) {
    figureRows.push([copy.excess, money(body.excess.value, locale), places(body.excess.places)]);
    figureRows.push([copy.atRisk, "—", places(body.excess.at_risk_places)]);
    figureRows.push([copy.stockOut, "—", places(body.excess.stock_out_places)]);
  }
  if (show(["waste", "waste_qty"])) {
    figureRows.push([copy.waste, money(body.waste.money, locale), moves(body.waste.movements)]);
  }
  if (body.turnover?.length) {
    figureRows.push([
      copy.turnover,
      body.turnover
        .map((row) => `${row.ratio} ${row.currency}`)
        .join(" · "),
      copy.turnoverHelp,
    ]);
  }
  if (body.reported) {
    const unconverted = [
      ...body.reported.received.unconverted,
      ...body.reported.consumed.unconverted,
      ...body.reported.waste.unconverted,
    ];
    const note = unconverted.length
      ? copy.reportingUnconverted.replace("{codes}", [...new Set(unconverted)].join(", "))
      : "";
    const reportedParts = [
      [copy.received, body.reported.received.amount],
      [copy.consumed, body.reported.consumed.amount],
      [copy.waste, body.reported.waste.amount],
    ]
      .filter((entry): entry is [string, string] => Boolean(entry[1]))
      .map(([label, amount]) => `${label} ${amount} ${body.reported?.currency}`);
    figureRows.push([
      copy.reportingCurrency,
      reportedParts.join(" · ") || "—",
      note,
    ]);
  }
  return (
    <>
      <BoughtAheadReport />
      {figureRows.length > 0 ? (
        <DataTable head={[copy.measure, copy.money, copy.count]} numeric={[1, 2]}>
          <FigureRows rows={figureRows} />
        </DataTable>
      ) : null}
      {(body.comparisons?.length ?? 0) > 0 ? (
        <PurchaseComparisonTable
          rows={body.comparisons}
          total={body.comparison_total ?? body.comparisons.length}
          locale={locale}
          copy={copy}
          consumeRecorded={!body.meta.notes?.includes("consumption_follows_receipts")}
          complete={complete}
        />
      ) : null}
      {show(["excess_value", "excess_cover"]) ? (
        <div className="grid gap-6">
          <CoverList title={copy.excess} rows={body.top_overbought} locale={locale} copy={copy} />
          <CoverList title={copy.atRisk} rows={body.top_at_risk} locale={locale} copy={copy} />
        </div>
      ) : null}
    </>
  );
}

function CoverList({ title, rows, locale, copy }: { title: string; rows: CoverRow[]; locale: string; copy: Copy }) {
  const { auth, settings } = useSelectedBin();
  const canOpen = insightLinkAllowed("/procurement", auth, settings);
  const head = [copy.product, copy.site, copy.coverDays, copy.status, ...(canOpen ? [""] : [])];
  return (
    <Section title={title}>
      {rows.length === 0 ? (
        <Empty copy={copy} />
      ) : (
        <DataTable head={head} numeric={[2]}>
          {rows.map((row) => (
            <tr key={`${row.place.item_id}-${row.place.site_id}`} className="align-top">
              <ProductCell place={row.place} />
              <td className={cell}>{row.place.site_code}</td>
              <td className={numCell}>{num(row.cover_days, locale, 1)}</td>
              <td className={cell}>
                <Status status={row.status} copy={copy} />
              </td>
              {canOpen ? (
                <td className={`${cell} text-right whitespace-nowrap`}>
                  <Link
                    href={`/procurement?tab=orders&item_id=${row.place.item_id}&site_id=${row.place.site_id}&status=open`}
                    className="underline underline-offset-2 text-teal hover:text-teal-deep"
                  >
                    {copy.openOrders}
                  </Link>
                </td>
              ) : null}
            </tr>
          ))}
        </DataTable>
      )}
    </Section>
  );
}

function PurchasingBody({ body, locale, copy, complete = false }: BodyProps<Purchasing> & { complete?: boolean }) {
  const moves = (n: number) => countOf(copy.movements, n, locale);
  const ppv = new Map<string, { group: Group; money: Money[]; flagged: boolean }>();
  for (const row of body.ppv) {
    const entry = ppv.get(row.group.key) ?? { group: row.group, money: [], flagged: false };
    entry.money.push({ currency: row.currency, amount: row.variance });
    entry.flagged ||= row.flagged;
    ppv.set(row.group.key, entry);
  }
  const anyFlagged = body.ppv.some((row) => row.flagged);
  return (
    <>
      <DataTable head={[copy.measure, copy.money, copy.count]} numeric={[1, 2]}>
        <FigureRows
          rows={[
            [copy.committed, money(body.committed.total, locale), moves(body.committed.movements)],
            [copy.received, money(body.received.total, locale), moves(body.received.movements)],
          ]}
        />
      </DataTable>
      <PurchaseComparisonTable
        rows={body.comparisons ?? []}
        total={body.comparison_total ?? body.comparisons?.length ?? 0}
        locale={locale}
        copy={copy}
        consumeRecorded={!body.meta.notes?.includes("consumption_follows_receipts")}
          complete={complete}
      />
      <Section title={copy.paidVsOrdered}>
        {body.ppv.length === 0 ? (
          <Empty copy={copy} />
        ) : (
          <DataTable head={[copy.groupBy, copy.money, ...(anyFlagged ? [copy.status] : [])]} numeric={[1]}>
            {[...ppv.values()].map((row) => (
              <tr key={row.group.key}>
                <td className={cell}>{row.group.name || row.group.code}</td>
                <td className={moneyCell}>{money(row.money, locale)}</td>
                {anyFlagged ? (
                  <td className={cell}>
                    {row.flagged ? <span className="font-medium text-warn">{copy.flagged}</span> : null}
                  </td>
                ) : null}
              </tr>
            ))}
          </DataTable>
        )}
      </Section>
    </>
  );
}

function StockBody({ body, locale, copy, complete = false }: BodyProps<Stock> & { complete?: boolean }) {
  const shown = complete ? body.rows : body.rows.slice(0, STOCK_ROWS);
  return (
    <>
      <DataTable head={[copy.measure, copy.money, copy.count]} numeric={[1, 2]}>
        <FigureRows rows={[[copy.onHand, money(body.inventory_value, locale), countOf(copy.places, body.places, locale)]]} />
      </DataTable>
      <Section title={copy.coverDays}>
        {shown.length === 0 ? (
          <Empty copy={copy} />
        ) : (
          <>
            <DataTable head={[copy.product, copy.site, copy.onHand, copy.coverDays, copy.status]} numeric={[2, 3]}>
              {shown.map((row) => (
                <tr key={`${row.place.item_id}-${row.place.site_id}`} className="align-top">
                  <ProductCell place={row.place} />
                  <td className={cell}>{row.place.site_code}</td>
                  <td className={numCell}>
                    {num(row.on_hand, locale, 2)} <span className="text-ink-muted">{row.place.quantity_uom}</span>
                  </td>
                  <td className={numCell}>{num(row.cover_days, locale, 1)}</td>
                  <td className={cell}>
                    <Status status={row.status} copy={copy} />
                  </td>
                </tr>
              ))}
            </DataTable>
            {body.rows.length > shown.length ? (
              <p className="text-sm text-ink-muted">
                {copy.showingFirst
                  .replace("{shown}", num(shown.length, locale))
                  .replace("{total}", num(body.rows.length, locale))}
              </p>
            ) : null}
          </>
        )}
      </Section>
    </>
  );
}

function WasteBody({ body, locale, copy }: BodyProps<Waste>) {
  return (
    <>
      <DataTable head={[copy.measure, copy.money, copy.count]} numeric={[1, 2]}>
        <FigureRows rows={[[copy.waste, money(body.total, locale), countOf(copy.movements, body.movements, locale)]]} />
        {(body.rates ?? []).map((rate) => (
          <tr key={rate.currency}>
            <th scope="row" className={`${cell} text-left font-medium`}>
              {copy.wasteRate} · {rate.currency}
            </th>
            <td className={`${numCell} ${rate.above_target ? "text-warn font-medium" : ""}`}>
              {rate.rate_pct == null ? "—" : `${num(rate.rate_pct, locale, 1)}%`}
            </td>
            <td className={`${numCell} text-warn font-medium`}>{rate.above_target ? copy.aboveTarget : null}</td>
          </tr>
        ))}
      </DataTable>
      <Section title={copy.reasons}>
        {body.groups.length === 0 ? (
          <Empty copy={copy} />
        ) : (
          <DataTable head={[copy.groupBy, copy.count, copy.reasons]} numeric={[1]}>
            {body.groups.map((group) => (
              <tr key={group.group.key} className="align-top">
                <td className={cell}>{group.group.name || group.group.code}</td>
                <td className={numCell}>{countOf(copy.movements, group.movements, locale)}</td>
                <td className={`${cell} text-ink-muted`}>
                  {group.reasons
                    .map((reason) => copy.reasonCodes[reason.reason_code] ?? reason.reason_code.replaceAll("_", " "))
                    .join(", ")}
                </td>
              </tr>
            ))}
          </DataTable>
        )}
      </Section>
    </>
  );
}

function ExpiryBody({ body, locale, copy, complete = false }: BodyProps<Expiry> & { complete?: boolean }) {
  const lots = (n: number) => countOf(copy.lots, n, locale);
  const shown = complete ? body.lots : body.lots.slice(0, EXPIRY_ROWS);
  return (
    <>
      <DataTable head={[copy.measure, copy.money, copy.count]} numeric={[1, 2]}>
        <FigureRows
          rows={[
            ...body.buckets.map(
              (bucket) =>
                [
                  copy.withinDays.replace("{days}", String(bucket.up_to_days)),
                  money(bucket.money, locale),
                  lots(bucket.lots),
                ] as [string, string, string],
            ),
            [copy.expiredLots, money(body.expired.money, locale), lots(body.expired.lots)],
            [copy.noExpiryLots, "—", lots(body.no_expiry_lots)],
          ]}
        />
      </DataTable>
      <Section title={copy.soonestLots}>
        {shown.length === 0 ? (
          <Empty copy={copy} />
        ) : (
          <>
            <DataTable head={[copy.lot, copy.product, copy.site, copy.daysLeft, copy.status]} numeric={[3]}>
              {shown.map((lot) => (
                <tr key={lot.lot_code} className="align-top">
                  <td className={`${cell} font-mono text-xs break-all`}>
                    {lot.lot_code}
                    {lot.status === "expiring" ? (
                      <span className="mt-1 flex flex-wrap gap-x-3 font-sans">
                        <LotAction
                          href={`/transfers?item_id=${lot.place.item_id}&source_site_id=${lot.place.site_id}`}
                          label={copy.panelOpenTransfers}
                          denied={copy.panelActionUnavailable}
                        />
                        <LotAction
                          href={`/stock/consume?item_id=${lot.place.item_id}`}
                          label={copy.panelOpenConsume}
                          denied={copy.panelActionUnavailable}
                        />
                      </span>
                    ) : null}
                  </td>
                  <ProductCell place={lot.place} />
                  <td className={cell}>{lot.place.site_code}</td>
                  <td className={numCell}>{num(lot.days_left, locale)}</td>
                  <td className={cell}>
                    <Status status={lot.status} copy={copy} />
                  </td>
                </tr>
              ))}
            </DataTable>
            {body.lots.length > shown.length ? (
              <p className="text-sm text-ink-muted">
                {copy.showingFirst
                  .replace("{shown}", num(shown.length, locale))
                  .replace("{total}", num(body.lots.length, locale))}
              </p>
            ) : null}
          </>
        )}
      </Section>
    </>
  );
}

function LotAction({ href, label, denied }: { href: string; label: string; denied: string }) {
  const { auth, settings } = useSelectedBin();
  if (!insightLinkAllowed(href, auth, settings)) {
    return <span className="text-ink-muted">{denied}</span>;
  }
  return (
    <Link href={href} className="underline underline-offset-2 text-teal hover:text-teal-deep">
      {label}
    </Link>
  );
}
