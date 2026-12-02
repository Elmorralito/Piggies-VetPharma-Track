"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import {
  PrefsTable,
  PrefsTablePanel,
  productTagsFilterColumn,
  TableFilterControl,
  TablePrefsControl,
  uniqueSortedTags,
  usePagedList,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import type { MessageCatalog } from "@/i18n/messages/en_US";
import { apiFetch } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { getInsightsDisplayConfig } from "@/lib/insightsAdmin";
import { getInventoryItems, getSuppliers } from "@/lib/referenceData";
import { insightLinkAllowed } from "@/lib/modules";

import { BoughtAheadReport } from "./BoughtAheadReport";
import { isPrintingDashboard, subscribePrintingDashboard } from "./dashboardConfig";
import {
  ExpiryBucketChart,
  InsightKpiGrid,
  sparkValues,
  type ExpiryBucket,
  type InsightKpi,
  type InsightKpiTone,
} from "./InsightsKpis";

type Copy = MessageCatalog["insights"];

type Money = { currency: string; amount: string; previous?: string; change_pct?: string | null };
type SeriesPoint = { bucket_start: string; money: { currency: string; amount: string }[] };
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
  supplier_id?: string;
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
  received: { movements: number; money?: Money[]; series?: SeriesPoint[] };
  consumed: { movements: number; money?: Money[]; series?: SeriesPoint[] };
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
  committed: { total: Money[]; movements: number; series?: SeriesPoint[] };
  received: { total: Money[]; movements: number; series?: SeriesPoint[] };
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

function tagOf(locale: string): string {
  return locale === "es_LATAM" ? "es-CO" : "en-US";
}

function formatMoneyRow(row: Money, locale: string): string {
  return new Intl.NumberFormat(tagOf(locale), {
    style: "currency",
    currency: row.currency,
    maximumFractionDigits: 0,
  })
    .format(Number(row.amount))
    .replaceAll(" ", "\u00a0");
}

function money(rows: Money[] | undefined, locale: string): string {
  if (!rows || rows.length === 0) return "—";
  return rows.map((row) => formatMoneyRow(row, locale)).join("\u00a0· ");
}

/** Prefer reporting (or first) currency as the scan figure; park the rest on a detail line. */
function moneyFocus(
  rows: Money[] | undefined,
  locale: string,
  copy: Copy,
  preferred?: string | null,
): { value: string; also?: string } {
  if (!rows || rows.length === 0) return { value: "—" };
  const pick =
    (preferred ? rows.find((row) => row.currency === preferred) : undefined) ?? rows[0];
  const rest = rows.filter((row) => row !== pick);
  return {
    value: formatMoneyRow(pick, locale),
    also:
      rest.length > 0
        ? copy.overviewAlsoMoney.replace("{money}", rest.map((row) => formatMoneyRow(row, locale)).join("\u00a0· "))
        : undefined,
  };
}

function changeDir(rows: Money[] | undefined): InsightKpi["deltaDir"] {
  const pct = rows?.find((row) => row.change_pct != null && row.change_pct !== "")?.change_pct;
  if (pct == null || pct === "") return null;
  const value = Number(pct);
  if (!Number.isFinite(value)) return null;
  if (value > 0.05) return "up";
  if (value < -0.05) return "down";
  return "flat";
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

  // Stable query string avoids refetch when useSearchParams identity churns.
  const queryKey = search.toString();
  useEffect(() => {
    let live = true;
    setError(null);
    setModuleOff(false);
    setBody(null);
    apiFetch<Body>(PATH[kind], { searchParams: paramsOf(new URLSearchParams(queryKey), kind) })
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
    // copy is locale catalog; refetch only when filters/kind/route change.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- queryKey replaces `search`
  }, [kind, queryKey, pathname, router]);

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
        <p className="vp-callout-warn px-3 py-2 text-sm text-pretty" role="note">
          {copy.consumedFollowsReceipts}
        </p>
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

function moneyDelta(
  rows: Money[] | undefined,
  locale: string,
  copy: Copy,
  preferred?: string | null,
): string | null {
  if (!rows?.length) return null;
  const ranked =
    preferred && rows.some((row) => row.currency === preferred)
      ? [...rows].sort((a, b) => Number(b.currency === preferred) - Number(a.currency === preferred))
      : rows;
  const withPrior = ranked.filter((row) => row.previous != null && row.previous !== "");
  if (withPrior.length === 0) return null;
  // One prior figure for scan; prefer reporting currency when present.
  const lead = withPrior[0];
  const prior = new Intl.NumberFormat(tagOf(locale), {
    style: "currency",
    currency: lead.currency,
    maximumFractionDigits: 0,
  })
    .format(Number(lead.previous))
    .replaceAll(" ", "\u00a0");
  const parts = [copy.vsPrevious.replace("{money}", prior)];
  const pct = withPrior.find((row) => row.change_pct != null && row.change_pct !== "")?.change_pct;
  if (pct != null && pct !== "") {
    const value = Number(pct);
    if (Number.isFinite(value)) {
      const shown = num(Math.abs(value), locale, 1);
      const template =
        value > 0.05 ? copy.changePctUp : value < -0.05 ? copy.changePctDown : copy.changePctFlat;
      parts.unshift(template.replace("{pct}", shown));
    }
  }
  return parts.join(" · ");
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

function purchaseLineSortValue(row: PurchaseLine, columnId: string, copy: Copy): string | number {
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
      return reasonsOf(row, copy).join(" ");
    case "tags":
      return "";
    default:
      return "";
  }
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
  const catalogCopy = messages.catalog;
  const { auth, settings } = useSelectedBin();
  const canOpenPo = insightLinkAllowed("/procurement", auth, settings);
  const canOpenSuppliers = insightLinkAllowed("/suppliers", auth, settings);
  const [tagsByItemId, setTagsByItemId] = useState<Map<string, string[]>>(new Map());
  const [supplierIdByCode, setSupplierIdByCode] = useState<Map<string, string>>(new Map());
  const catalogTagOptions = useMemo(
    () => uniqueSortedTags([...tagsByItemId.values()]),
    [tagsByItemId],
  );

  useEffect(() => {
    let live = true;
    Promise.all([getInventoryItems(), getSuppliers()])
      .then(([items, suppliers]) => {
        if (!live) return;
        const map = new Map<string, string[]>();
        for (const item of items) map.set(item.id, item.tags ?? []);
        setTagsByItemId(map);
        const byCode = new Map<string, string>();
        for (const supplier of suppliers) byCode.set(supplier.code, supplier.id);
        setSupplierIdByCode(byCode);
      })
      .catch(() => {
        if (!live) return;
        setTagsByItemId(new Map());
        setSupplierIdByCode(new Map());
      });
    return () => {
      live = false;
    };
  }, []);

  const supplierIdForRow = useCallback(
    (row: PurchaseLine) => row.supplier_id ?? supplierIdByCode.get(row.supplier_code) ?? null,
    [supplierIdByCode],
  );

  const useStatusOptions = useMemo(
    () =>
      (["consumed", "partial", "none", "pending"] as const).map((status) => ({
        value: status,
        label: copy[USE_STATUS[status].key] as string,
      })),
    [copy],
  );

  const columns = useMemo<TableColumnDef[]>(
    () => [
      { id: "po", label: copy.purchaseOrder, dataType: "text" },
      { id: "product", label: copy.product, dataType: "text" },
      { id: "supplier", label: copy.supplier, dataType: "text" },
      { id: "site", label: copy.site, dataType: "text" },
      { id: "ordered", label: copy.ordered, dataType: "number" },
      { id: "received", label: copy.received, dataType: "number" },
      ...(consumeRecorded
        ? [
            { id: "consumed", label: copy.consumed, dataType: "number" as const },
            {
              id: "use",
              label: copy.useStatus,
              dataType: "select" as const,
              filterOptions: useStatusOptions,
            },
          ]
        : []),
      { id: "waste", label: copy.waste, dataType: "number" },
      { id: "remaining", label: copy.remaining, dataType: "number" },
      { id: "movements", label: copy.purchaseMovements, dataType: "number" },
      { id: "opportunity", label: copy.opportunity, dataType: "text" },
      ...(catalogTagOptions.length > 0
        ? [productTagsFilterColumn(catalogCopy.tags, catalogTagOptions, { defaultOrder: 20 })]
        : [
            {
              id: "tags",
              label: catalogCopy.tags,
              defaultOrder: 20,
              defaultVisible: false,
              dataType: "text" as const,
              filterable: true,
            },
          ]),
    ],
    [catalogCopy.tags, catalogTagOptions, consumeRecorded, copy, useStatusOptions],
  );
  const prefs = useTablePrefs("insights.purchaseLines", columns, { userId: auth?.user_id });
  const sorted = useMemo(
    () =>
      prefs.filterAndSortRows(
        rows,
        (row, columnId) => purchaseLineSortValue(row, columnId, copy),
        (row, columnId) => {
          if (columnId === "tags") return tagsByItemId.get(row.item_id) ?? [];
          if (columnId === "product") return `${row.item_code} ${row.item_name}`;
          if (columnId === "po") return `${row.po_number} ${row.line_number}`;
          if (columnId === "use") return row.use_status ?? "";
          if (columnId === "opportunity") return reasonsOf(row, copy).join(" ");
          return purchaseLineSortValue(row, columnId, copy);
        },
      ),
    [copy, prefs, rows, tagsByItemId],
  );
  const paging = usePagedList(sorted, prefs.pageSize);
  const shown = complete ? sorted : paging.pageRows;
  const numeric = new Set(["ordered", "received", "consumed", "waste", "remaining", "movements"]);

  const renderQty = (value: string, uom: string) => (
    <>
      {num(value, locale, 2)} <span className="text-ink-muted">{uom}</span>
    </>
  );

  return (
    <section className="space-y-2.5 min-w-0">
      <PrefsTablePanel
        title={copy.purchasesVersusUse}
        description={copy.purchaseLineNote}
        prefs={prefs}
        prefsLabels={messages.tablePrefs}
        showPrefs={rows.length > 0}
      >
        <PrefsTable
          prefs={prefs}
          rows={shown}
          getRowKey={(row) => row.line_id}
          getRowClassName={(row) => (row.overbuy || row.over_cost ? "bg-warn-soft" : undefined)}
          empty={
            <p className="text-sm text-ink-muted py-2" role="status">
              {copy.purchaseLinesEmpty}
            </p>
          }
          cellClassName={(col) => (numeric.has(col.id) ? "text-right tabular-nums whitespace-nowrap" : undefined)}
          pagination={
            complete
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
          renderCell={(col, row) => {
            const reasons = reasonsOf(row, copy);
            const flagged = row.overbuy || row.over_cost;
            switch (col.id) {
              case "po":
                return (
                  <>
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
                  </>
                );
              case "product":
                return (
                  <>
                    <Link
                      href={`/catalog/items/${row.item_id}`}
                      className="underline underline-offset-2 text-teal hover:text-teal-deep"
                    >
                      {row.item_code}
                    </Link>
                    <span className="block text-xs text-ink-muted break-words">{row.item_name}</span>
                  </>
                );
              case "supplier": {
                const label = row.supplier_name || row.supplier_code;
                const supplierId = supplierIdForRow(row);
                if (canOpenSuppliers && supplierId) {
                  return (
                    <Link
                      href={`/suppliers?supplier_id=${encodeURIComponent(supplierId)}`}
                      className="underline underline-offset-2 text-teal hover:text-teal-deep break-words"
                    >
                      {label}
                    </Link>
                  );
                }
                return label;
              }
              case "site":
                return row.site_code;
              case "ordered":
                return renderQty(row.ordered_qty, row.quantity_uom);
              case "received":
                return renderQty(row.received_qty, row.quantity_uom);
              case "consumed":
                return renderQty(row.consumed_qty, row.quantity_uom);
              case "use":
                return row.use_status && USE_STATUS[row.use_status] ? (
                  <span className={`font-medium ${USE_STATUS[row.use_status].tone}`}>
                    {copy[USE_STATUS[row.use_status].key] as string}
                  </span>
                ) : null;
              case "waste":
                return renderQty(row.wasted_qty, row.quantity_uom);
              case "remaining":
                return renderQty(row.on_hand_qty, row.quantity_uom);
              case "movements":
                return num(row.movements ?? 0, locale);
              case "tags": {
                const tags = tagsByItemId.get(row.item_id) ?? [];
                return tags.length === 0 ? <span className="text-ink-muted">—</span> : tags.join(", ");
              }
              default:
                return reasons.length === 0 ? (
                  <span className="text-ink-muted">{copy.statusOk}</span>
                ) : (
                  <span className={flagged ? "font-medium text-warn" : "text-ink"}>
                    {reasons.join(" · ")}
                    {row.opportunity_value ? ` · ${money(row.opportunity_value, locale)}` : ""}
                  </span>
                );
            }
          }}
        />
      </PrefsTablePanel>
      {total > rows.length ? (
        <p className="text-sm text-ink-muted vp-print-hide">
          {copy.showingFirst.replace("{shown}", num(rows.length, locale)).replace("{total}", num(total, locale))}
        </p>
      ) : null}
    </section>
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
  const preferred = body.reported?.currency ?? null;
  const proxyConsume = body.meta.notes?.includes("consumption_follows_receipts") ?? false;
  const pressure: InsightKpi[] = [];
  const flow: InsightKpi[] = [];

  if (show(["excess_value", "excess_cover"])) {
    const excessFocus = moneyFocus(body.excess.value, locale, copy, preferred);
    pressure.push({
      id: "stock-out",
      label: copy.stockOut,
      value: places(body.excess.stock_out_places),
      tone: body.excess.stock_out_places > 0 ? "risk" : "ok",
    });
    pressure.push({
      id: "at-risk",
      label: copy.atRisk,
      value: places(body.excess.at_risk_places),
      tone: body.excess.at_risk_places > 0 ? "warn" : "ok",
    });
    pressure.push({
      id: "excess",
      label: copy.excess,
      value: excessFocus.value,
      detail: [places(body.excess.places), excessFocus.also].filter(Boolean).join(" · ") || undefined,
      tone: body.excess.places > 0 ? "excess" : "ok",
    });
  }

  if (show(["received_spend", "received_qty"])) {
    const focus = moneyFocus(body.received.money, locale, copy, preferred);
    flow.push({
      id: "received",
      label: copy.received,
      value: focus.value,
      detail: [moves(body.received.movements), focus.also, proxyConsume ? copy.overviewProxyConsumed : null]
        .filter(Boolean)
        .join(" · "),
      delta: moneyDelta(body.received.money, locale, copy, preferred),
      deltaDir: changeDir(body.received.money),
      spark: sparkValues(body.received.series, body.received.money),
      tone: "neutral",
    });
  }
  // When consume is a receipt proxy, a twin Consumed card adds no signal — keep Received only.
  if (!proxyConsume && show(["consumed_cost", "consumed_qty"])) {
    const focus = moneyFocus(body.consumed.money, locale, copy, preferred);
    flow.push({
      id: "consumed",
      label: copy.consumed,
      value: focus.value,
      detail: [moves(body.consumed.movements), focus.also].filter(Boolean).join(" · "),
      delta: moneyDelta(body.consumed.money, locale, copy, preferred),
      deltaDir: changeDir(body.consumed.money),
      spark: sparkValues(body.consumed.series, body.consumed.money),
      tone: "ok",
    });
  }
  if (show(["waste", "waste_qty"])) {
    const focus = moneyFocus(body.waste.money, locale, copy, preferred);
    flow.push({
      id: "waste",
      label: copy.waste,
      value: focus.value,
      detail: [moves(body.waste.movements), focus.also].filter(Boolean).join(" · "),
      delta: moneyDelta(body.waste.money, locale, copy, preferred),
      deltaDir: changeDir(body.waste.money),
      spark: sparkValues(undefined, body.waste.money),
      tone: body.waste.movements > 0 ? "warn" : "ok",
    });
  }
  if (body.turnover?.length) {
    flow.push({
      id: "turnover",
      label: copy.turnover,
      value: body.turnover
        .map((row) => `${num(row.ratio, locale, 2)}\u00a0${row.currency}`)
        .join(" · "),
      detail: copy.turnoverHelp,
      tone: "neutral",
    });
  }
  if (body.reported) {
    const unconverted = [
      ...body.reported.received.unconverted,
      ...body.reported.consumed.unconverted,
      ...body.reported.waste.unconverted,
    ];
    const note = unconverted.length
      ? copy.reportingUnconverted.replace("{codes}", [...new Set(unconverted)].join(", "))
      : undefined;
    const reportedParts = [
      [copy.received, body.reported.received.amount],
      [copy.consumed, body.reported.consumed.amount],
      [copy.waste, body.reported.waste.amount],
    ]
      .filter((entry): entry is [string, string] => Boolean(entry[1]))
      .map(([label, amount]) => `${label} ${amount} ${body.reported?.currency}`);
    flow.push({
      id: "reporting",
      label: copy.reportingCurrency,
      value: reportedParts.join(" · ") || "—",
      detail: note,
      tone: unconverted.length ? "warn" : "neutral",
    });
  }

  const needsAttention =
    body.excess.stock_out_places > 0 || body.excess.at_risk_places > 0 || body.waste.movements > 0;

  return (
    <div className="vp-insights-overview space-y-6">
      {needsAttention ? (
        <div className="vp-insights-attention flex flex-wrap items-center gap-x-3 gap-y-2 text-sm" role="status">
          <span className="font-semibold tracking-wide uppercase text-[0.6875rem] text-ink-muted">
            {copy.panelAlerts}
          </span>
          {body.excess.stock_out_places > 0 ? (
            <span className="vp-insights-attention__chip" data-tone="risk">
              {copy.stockOut}: {places(body.excess.stock_out_places)}
            </span>
          ) : null}
          {body.excess.at_risk_places > 0 ? (
            <span className="vp-insights-attention__chip" data-tone="warn">
              {copy.atRisk}: {places(body.excess.at_risk_places)}
            </span>
          ) : null}
          {body.waste.movements > 0 ? (
            <span className="vp-insights-attention__chip" data-tone="warn">
              {copy.waste}: {moneyFocus(body.waste.money, locale, copy, preferred).value}
            </span>
          ) : null}
          <span className="flex flex-wrap gap-x-3 gap-y-1">
            <Link href="/insights/balance" className="underline underline-offset-2 text-teal hover:text-teal-deep">
              {copy.overviewOpenBalance}
            </Link>
            <Link href="/insights/expiry" className="underline underline-offset-2 text-teal hover:text-teal-deep">
              {copy.overviewOpenExpiry}
            </Link>
          </span>
        </div>
      ) : null}

      <div className="vp-insight-kpi-stack">
        {pressure.length > 0 ? (
          <InsightKpiGrid
            items={pressure}
            ariaLabel={copy.overviewPressure}
            title={copy.overviewPressure}
            titleHelp={copy.overviewPressureHelp}
            layout="pressure"
          />
        ) : null}
        {flow.length > 0 ? (
          <InsightKpiGrid
            items={flow}
            ariaLabel={copy.kpiStrip}
            title={copy.kpiStrip}
            titleHelp={copy.overviewKpiStripHelp}
          />
        ) : null}
      </div>

      {show(["excess_value", "excess_cover"]) ? (
        <div className="vp-insights-cover-grid grid gap-6 lg:grid-cols-2">
          <CoverList title={copy.excess} rows={body.top_overbought} locale={locale} copy={copy} />
          <CoverList title={copy.atRisk} rows={body.top_at_risk} locale={locale} copy={copy} />
        </div>
      ) : null}

      <BoughtAheadReport />

      {(body.comparisons?.length ?? 0) > 0 ? (
        <PurchaseComparisonTable
          rows={body.comparisons}
          total={body.comparison_total ?? body.comparisons.length}
          locale={locale}
          copy={copy}
          consumeRecorded={!proxyConsume}
          complete={complete}
        />
      ) : null}
    </div>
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
  const kpis: InsightKpi[] = [
    {
      id: "committed",
      label: copy.committed,
      value: money(body.committed.total, locale),
      detail: moves(body.committed.movements),
      delta: moneyDelta(body.committed.total, locale, copy),
      deltaDir: changeDir(body.committed.total),
      spark: sparkValues(body.committed.series, body.committed.total),
      tone: "neutral",
    },
    {
      id: "received",
      label: copy.received,
      value: money(body.received.total, locale),
      detail: moves(body.received.movements),
      delta: moneyDelta(body.received.total, locale, copy),
      deltaDir: changeDir(body.received.total),
      spark: sparkValues(body.received.series, body.received.total),
      tone: "ok",
    },
  ];
  return (
    <>
      <InsightKpiGrid items={kpis} ariaLabel={copy.kpiStrip} titleHelp={copy.kpiStripHelp} />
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
  const statusCounts = body.rows.reduce(
    (acc, row) => {
      acc[row.status] = (acc[row.status] ?? 0) + 1;
      return acc;
    },
    {} as Record<string, number>,
  );
  const kpis: InsightKpi[] = [
    {
      id: "on-hand",
      label: copy.onHand,
      value: money(body.inventory_value, locale),
      detail: countOf(copy.places, body.places, locale),
      tone: "neutral",
    },
  ];
  if (statusCounts.excess) {
    kpis.push({
      id: "stock-excess",
      label: copy.excess,
      value: countOf(copy.places, statusCounts.excess, locale),
      tone: "excess",
    });
  }
  if (statusCounts.at_risk) {
    kpis.push({
      id: "stock-at-risk",
      label: copy.atRisk,
      value: countOf(copy.places, statusCounts.at_risk, locale),
      tone: "warn",
    });
  }
  if (statusCounts.stock_out) {
    kpis.push({
      id: "stock-out",
      label: copy.stockOut,
      value: countOf(copy.places, statusCounts.stock_out, locale),
      tone: "risk",
    });
  }
  return (
    <>
      <InsightKpiGrid items={kpis} ariaLabel={copy.kpiStrip} titleHelp={copy.kpiStripHelp} />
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
  const kpis: InsightKpi[] = [
    {
      id: "waste",
      label: copy.waste,
      value: money(body.total, locale),
      detail: countOf(copy.movements, body.movements, locale),
      delta: moneyDelta(body.total, locale, copy),
      deltaDir: changeDir(body.total),
      tone: body.movements > 0 ? "warn" : "ok",
    },
    ...(body.rates ?? []).map((rate) => ({
      id: `waste-rate-${rate.currency}`,
      label: `${copy.wasteRate} · ${rate.currency}`,
      value: rate.rate_pct == null ? "—" : `${num(rate.rate_pct, locale, 1)}%`,
      detail: rate.above_target ? copy.aboveTarget : undefined,
      tone: (rate.above_target ? "warn" : "ok") as InsightKpiTone,
    })),
  ];
  return (
    <>
      <InsightKpiGrid items={kpis} ariaLabel={copy.kpiStrip} titleHelp={copy.kpiStripHelp} />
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

type ExpiryLot = Expiry["lots"][number];

function ExpiryLotsTable({
  lots,
  locale,
  copy,
  complete = false,
}: {
  lots: ExpiryLot[];
  locale: string;
  copy: Copy;
  complete?: boolean;
}) {
  const messages = useMessages();
  const { auth } = useSelectedBin();
  const columns = useMemo<TableColumnDef[]>(
    () => [
      { id: "lot", label: copy.lot, dataType: "text" },
      { id: "product", label: copy.product, dataType: "text" },
      { id: "site", label: copy.site, dataType: "text" },
      { id: "days", label: copy.daysLeft, dataType: "number" },
      {
        id: "status",
        label: copy.status,
        dataType: "select",
        filterOptions: [
          { value: "ok", label: copy.statusOk },
          { value: "expiring", label: copy.statusExpiring },
          { value: "expired", label: copy.statusExpired },
        ],
      },
    ],
    [copy],
  );
  const prefs = useTablePrefs("insights.expiryLots", columns, { userId: auth?.user_id });
  const filterAndSortRows = prefs.filterAndSortRows;
  const sorted = useMemo(
    () =>
      filterAndSortRows(
        lots,
        (row, columnId) => {
          switch (columnId) {
            case "lot":
              return row.lot_code;
            case "product":
              return row.place.item_code;
            case "site":
              return row.place.site_code;
            case "days":
              return row.days_left;
            case "status":
              return row.status;
            default:
              return "";
          }
        },
        (row, columnId) => {
          switch (columnId) {
            case "lot":
              return row.lot_code;
            case "product":
              return `${row.place.item_code} ${row.place.item_name ?? ""}`.trim();
            case "site":
              return row.place.site_code;
            case "days":
              return row.days_left;
            case "status":
              return row.status;
            default:
              return "";
          }
        },
      ),
    [filterAndSortRows, lots],
  );
  const paging = usePagedList(sorted, prefs.pageSize);
  const displayRows = complete ? sorted : paging.pageRows;

  const renderCell = useCallback(
    (column: TableColumnDef, lot: ExpiryLot) => {
      switch (column.id) {
        case "lot":
          return (
            <>
              <span className="font-mono text-xs break-all">{lot.lot_code}</span>
              {lot.status === "expiring" ? (
                <span className="mt-1 flex flex-wrap gap-x-3 font-sans text-sm">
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
            </>
          );
        case "product":
          return (
            <>
              <Link
                href={`/catalog/items/${lot.place.item_id}`}
                className="underline underline-offset-2 text-teal hover:text-teal-deep"
              >
                {lot.place.item_code}
              </Link>
              <span className="block text-xs text-ink-muted break-words">{lot.place.item_name}</span>
            </>
          );
        case "site":
          return lot.place.site_code;
        case "days":
          return num(lot.days_left, locale);
        case "status":
          return <Status status={lot.status} copy={copy} />;
        default:
          return null;
      }
    },
    [copy, locale],
  );

  return (
    <section className="space-y-2.5 min-w-0" aria-label={copy.soonestLots}>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h3 className="text-lg font-semibold tracking-tight text-ink m-0">{copy.soonestLots}</h3>
        {lots.length > 0 ? (
          <span className="inline-flex items-center gap-2 vp-print-hide">
            <TableFilterControl prefs={prefs} labels={messages.tablePrefs} />
            <TablePrefsControl prefs={prefs} labels={messages.tablePrefs} />
          </span>
        ) : null}
      </div>
      <PrefsTable
        prefs={prefs}
        rows={displayRows}
        getRowKey={(lot) => `${lot.lot_code}-${lot.place.site_id}`}
        renderCell={renderCell}
        cellClassName={(column) =>
          column.id === "days" ? "text-right tabular-nums whitespace-nowrap" : undefined
        }
        headerClassName={(column) => (column.id === "days" ? "text-right" : undefined)}
        empty={<Empty copy={copy} />}
        pagination={
          complete || sorted.length === 0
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

function ExpiryBody({ body, locale, copy, complete = false }: BodyProps<Expiry> & { complete?: boolean }) {
  const lots = (n: number) => countOf(copy.lots, n, locale);
  const buckets: ExpiryBucket[] = [
    ...body.buckets.map((bucket) => ({
      key: `within-${bucket.up_to_days}`,
      label: copy.withinDays.replace("{days}", String(bucket.up_to_days)),
      lots: bucket.lots,
      moneyLabel: money(bucket.money, locale),
      tone: (bucket.up_to_days <= 30 ? "warn" : "excess") as InsightKpiTone,
    })),
    {
      key: "expired",
      label: copy.expiredLots,
      lots: body.expired.lots,
      moneyLabel: money(body.expired.money, locale),
      tone: "risk" as InsightKpiTone,
    },
    {
      key: "no-expiry",
      label: copy.noExpiryLots,
      lots: body.no_expiry_lots,
      moneyLabel: "—",
      tone: "neutral" as InsightKpiTone,
    },
  ];
  const expiringLots = body.buckets.reduce((sum, bucket) => sum + bucket.lots, 0);
  const kpis: InsightKpi[] = [
    {
      id: "expiring-soon",
      label: copy.statusExpiring,
      value: lots(expiringLots),
      tone: expiringLots > 0 ? "warn" : "ok",
    },
    {
      id: "expired",
      label: copy.expiredLots,
      value: lots(body.expired.lots),
      detail: money(body.expired.money, locale),
      tone: body.expired.lots > 0 ? "risk" : "ok",
    },
  ];
  return (
    <>
      <InsightKpiGrid items={kpis} ariaLabel={copy.kpiStrip} titleHelp={copy.kpiStripHelp} />
      <ExpiryBucketChart title={copy.expiryExposure} buckets={buckets} empty={<Empty copy={copy} />} />
      <ExpiryLotsTable lots={body.lots} locale={locale} copy={copy} complete={complete} />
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
