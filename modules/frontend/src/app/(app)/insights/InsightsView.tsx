"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { ErrorPanel } from "@/components/ErrorPanel";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import type { MessageCatalog } from "@/i18n/messages/en_US";
import { apiFetch } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { insightLinkAllowed } from "@/lib/modules";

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

type Overview = {
  meta: Meta;
  received: { movements: number; money?: Money[] };
  consumed: { movements: number; money?: Money[] };
  excess: { places: number; at_risk_places: number; stock_out_places: number; value?: Money[] };
  waste: { movements: number; money?: Money[] };
  top_overbought: CoverRow[];
  top_at_risk: CoverRow[];
};

type Purchasing = {
  meta: Meta;
  committed: { total: Money[]; movements: number };
  received: { total: Money[]; movements: number };
  ppv: { group: Group; currency: string; variance: string; flagged: boolean }[];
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
  for (const key of ["site_id", "item_class", "from", "to"]) {
    const value = search.get(key);
    if (value) out[key] = value;
  }
  const group = search.get("group_by");
  if (group && !(kind === "overview" && group === "supplier")) out.group_by = group;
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

export function InsightsView({ kind }: { kind: InsightsKind }) {
  const t = useMessages();
  const copy = t.insights;
  const { locale } = useLocale();
  const search = useSearchParams();
  const [body, setBody] = useState<Body | null>(null);
  const [error, setError] = useState<{ title: string; guidance: string } | null>(null);

  useEffect(() => {
    let live = true;
    setError(null);
    setBody(null);
    apiFetch<Body>(PATH[kind], { searchParams: paramsOf(search, kind) })
      .then((found) => {
        if (live) setBody(found);
      })
      .catch((err: unknown) => {
        if (!live) return;
        if (err instanceof ApiClientError && err.errorCode === "INSIGHTS_FEATURE_DISABLED") {
          setError({ title: copy.featureOffTitle, guidance: copy.featureOff });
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
  }, [kind, search, copy]);

  if (error) return <ErrorPanel title={error.title} guidance={error.guidance} />;
  if (!body) {
    return (
      <p className="text-sm text-ink-muted" role="status">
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
      {kind === "overview" ? <OverviewBody body={body} locale={locale} copy={copy} /> : null}
      {kind === "purchasing" ? <PurchasingBody body={body} locale={locale} copy={copy} /> : null}
      {kind === "stock" ? <StockBody body={body} locale={locale} copy={copy} /> : null}
      {kind === "waste" ? <WasteBody body={body} locale={locale} copy={copy} /> : null}
      {kind === "expiry" ? <ExpiryBody body={body} locale={locale} copy={copy} /> : null}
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

function OverviewBody({ body, locale, copy }: BodyProps<Overview>) {
  const moves = (n: number) => countOf(copy.movements, n, locale);
  const places = (n: number) => countOf(copy.places, n, locale);
  return (
    <>
      <DataTable head={[copy.measure, copy.money, copy.count]} numeric={[1, 2]}>
        <FigureRows
          rows={[
            [copy.received, money(body.received.money, locale), moves(body.received.movements)],
            [copy.consumed, money(body.consumed.money, locale), moves(body.consumed.movements)],
            [copy.excess, money(body.excess.value, locale), places(body.excess.places)],
            [copy.atRisk, "—", places(body.excess.at_risk_places)],
            [copy.stockOut, "—", places(body.excess.stock_out_places)],
            [copy.waste, money(body.waste.money, locale), moves(body.waste.movements)],
          ]}
        />
      </DataTable>
      <div className="grid gap-6">
        <CoverList title={copy.excess} rows={body.top_overbought} locale={locale} copy={copy} />
        <CoverList title={copy.atRisk} rows={body.top_at_risk} locale={locale} copy={copy} />
      </div>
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

function PurchasingBody({ body, locale, copy }: BodyProps<Purchasing>) {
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

function StockBody({ body, locale, copy }: BodyProps<Stock>) {
  const shown = body.rows.slice(0, STOCK_ROWS);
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

function ExpiryBody({ body, locale, copy }: BodyProps<Expiry>) {
  const lots = (n: number) => countOf(copy.lots, n, locale);
  const shown = body.lots.slice(0, EXPIRY_ROWS);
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
                  <td className={`${cell} font-mono text-xs break-all`}>{lot.lot_code}</td>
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
