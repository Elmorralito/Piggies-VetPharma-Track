"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";
import { insightLinkAllowed } from "@/lib/modules";

type Money = { currency: string; amount: string; previous?: string };
type Group = { key: string; code: string; name: string };
type Place = { item_code: string; item_name: string; site_code: string; site_id: string; item_id: string; quantity_uom: string };

type Meta = {
  cost_visible: boolean;
  scope: { mode: string; sites: number | null };
  notes: string[];
};

type Overview = {
  meta: Meta;
  received: { movements: number; money?: Money[] };
  consumed: { movements: number; money?: Money[] };
  excess: { places: number; at_risk_places: number; stock_out_places: number; value?: Money[] };
  waste: { movements: number; money?: Money[]; rates?: { currency: string; rate_pct: string | null; above_target: boolean }[] };
  expiring?: { lots: number; expired_lots: number; money?: Money[] };
  top_overbought: { place: Place; cover_days: string | null; status: string }[];
  top_at_risk: { place: Place; cover_days: string | null; status: string }[];
  top_waste: { group: Group; movements: number }[];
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
  rows: { place: Place; on_hand: string; cover_days: string | null; status: string }[];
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

export type InsightsKind = "overview" | "purchasing" | "stock" | "waste" | "expiry";

const PATH: Record<InsightsKind, string> = {
  overview: "insights/overview",
  purchasing: "insights/purchasing",
  stock: "insights/stock",
  waste: "insights/waste",
  expiry: "insights/expiry",
};

function money(rows: Money[] | undefined, locale: string): string {
  if (!rows || rows.length === 0) return "—";
  const tag = locale === "es_LATAM" ? "es-CO" : "en-US";
  return rows
    .map((row) =>
      new Intl.NumberFormat(tag, { style: "currency", currency: row.currency, maximumFractionDigits: 0 }).format(
        Number(row.amount),
      ),
    )
    .join(" · ");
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

export function InsightsView({ kind }: { kind: InsightsKind }) {
  const t = useMessages();
  const copy = t.insights;
  const { locale } = useLocale();
  const search = useSearchParams();
  const [body, setBody] = useState<Overview & Purchasing & Stock & Waste & Expiry | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setError(null);
    setBody(null);
    apiFetch<Overview & Purchasing & Stock & Waste & Expiry>(PATH[kind], { searchParams: paramsOf(search, kind) })
      .then((found) => {
        if (live) setBody(found);
      })
      .catch((err: unknown) => {
        if (!live) return;
        if (err instanceof ApiClientError && err.errorCode === "INSIGHTS_FEATURE_DISABLED") setError(copy.featureOff);
        else if (err instanceof ApiClientError && err.errorCode === "INSIGHTS_RANGE_TOO_LARGE") setError(copy.rangeTooLarge);
        else if (err instanceof ApiClientError && err.status === 403) setError(copy.forbidden);
        else setError(err instanceof Error ? err.message : copy.forbidden);
      });
    return () => {
      live = false;
    };
  }, [kind, search, copy.featureOff, copy.forbidden, copy.rangeTooLarge]);

  if (error) return <p className="vp-panel text-sm text-ink-muted text-pretty">{error}</p>;
  if (!body) return <p className="text-sm text-ink-muted" role="status">{copy.loading}</p>;

  const scope =
    body.meta.scope.sites == null
      ? body.meta.scope.mode
      : `${body.meta.scope.mode} · ${body.meta.scope.sites}`;

  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-muted">
        {copy.scopeLine}: {scope}
        {body.meta.cost_visible ? "" : ` · ${copy.costHidden}`}
      </p>
      {kind === "overview" ? <OverviewBody body={body} locale={locale} /> : null}
      {kind === "purchasing" ? <PurchasingBody body={body} locale={locale} /> : null}
      {kind === "stock" ? <StockBody body={body} locale={locale} /> : null}
      {kind === "waste" ? <WasteBody body={body} locale={locale} /> : null}
      {kind === "expiry" ? <ExpiryBody body={body} locale={locale} /> : null}
    </div>
  );
}

function OverviewBody({ body, locale }: { body: Overview; locale: string }) {
  const copy = useMessages().insights;
  const figures = [
    [copy.received, money(body.received.money, locale), String(body.received.movements)],
    [copy.consumed, money(body.consumed.money, locale), String(body.consumed.movements)],
    [copy.excess, money(body.excess.value, locale), String(body.excess.places)],
    [copy.atRisk, "—", String(body.excess.at_risk_places)],
    [copy.stockOut, "—", String(body.excess.stock_out_places)],
    [copy.waste, money(body.waste.money, locale), String(body.waste.movements)],
  ];
  return (
    <>
      <table className="w-full text-sm">
        <tbody>
          {figures.map(([label, value, count]) => (
            <tr key={label} className="border-b border-line">
              <th scope="row" className="text-left font-medium py-2 pr-4">{label}</th>
              <td className="font-mono py-2">{value}</td>
              <td className="font-mono text-ink-muted py-2 text-right">{count}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <CoverList title={copy.excess} rows={body.top_overbought} />
      <CoverList title={copy.atRisk} rows={body.top_at_risk} />
    </>
  );
}

function CoverList({ title, rows }: { title: string; rows: Overview["top_overbought"] }) {
  const copy = useMessages().insights;
  const { auth, settings } = useSelectedBin();
  if (rows.length === 0) return null;
  return (
    <section className="space-y-2">
      <h2 className="text-lg font-semibold text-ink">{title}</h2>
      <ul className="divide-y divide-line border-y border-line">
        {rows.map((row) => (
          <li key={`${row.place.item_id}-${row.place.site_id}`} className="flex flex-wrap justify-between gap-2 py-2 text-sm">
            <span>
              {row.place.item_code} · {row.place.site_code}
              <span className="text-ink-muted"> · {row.status}</span>
            </span>
            {insightLinkAllowed(
              `/procurement?tab=orders&item_id=${row.place.item_id}&site_id=${row.place.site_id}&status=open`,
              auth,
              settings,
            ) ? (
              <Link
                className="underline text-teal"
                href={`/procurement?tab=orders&item_id=${row.place.item_id}&site_id=${row.place.site_id}&status=open`}
              >
                {copy.openItem}
              </Link>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

function PurchasingBody({ body, locale }: { body: Purchasing; locale: string }) {
  const copy = useMessages().insights;
  return (
    <div className="space-y-3 text-sm">
      <p>
        {copy.committed}: <span className="font-mono">{money(body.committed.total, locale)}</span>
      </p>
      <p>
        {copy.received}: <span className="font-mono">{money(body.received.total, locale)}</span>
      </p>
      <h2 className="text-lg font-semibold text-ink">{copy.paidVsOrdered}</h2>
      <ul className="divide-y divide-line border-y border-line">
        {body.ppv.map((row) => (
          <li key={row.group.key} className="flex justify-between py-2">
            <span>
              {row.group.name || row.group.code}
              {row.flagged ? <span className="text-warn"> · </span> : null}
            </span>
            <span className="font-mono">{money([{ currency: row.currency, amount: row.variance }], locale)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function StockBody({ body, locale }: { body: Stock; locale: string }) {
  const copy = useMessages().insights;
  return (
    <div className="space-y-3">
      <p className="text-sm">
        {copy.onHand}: <span className="font-mono">{money(body.inventory_value, locale)}</span>
        <span className="text-ink-muted"> · {body.places}</span>
      </p>
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-ink-muted border-b border-line">
            <th className="py-2 font-medium">{copy.stock}</th>
            <th className="py-2 font-medium">{copy.onHand}</th>
            <th className="py-2 font-medium">{copy.coverDays}</th>
            <th className="py-2 font-medium">{copy.status}</th>
          </tr>
        </thead>
        <tbody>
          {body.rows.slice(0, 40).map((row) => (
            <tr key={`${row.place.item_id}-${row.place.site_id}`} className="border-b border-line">
              <td className="py-2">
                {row.place.item_code} · {row.place.site_code}
              </td>
              <td className="font-mono py-2">{row.on_hand}</td>
              <td className="font-mono py-2">{row.cover_days == null ? "—" : Number(row.cover_days).toFixed(1)}</td>
              <td className="py-2">{row.status}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function WasteBody({ body, locale }: { body: Waste; locale: string }) {
  const copy = useMessages().insights;
  return (
    <div className="space-y-3 text-sm">
      <p>
        {copy.waste}: <span className="font-mono">{money(body.total, locale)}</span>
        <span className="text-ink-muted"> · {body.movements}</span>
      </p>
      {(body.rates ?? []).map((rate) => (
        <p key={rate.currency}>
          {copy.wasteRate}: <span className="font-mono">{rate.rate_pct == null ? "—" : `${Number(rate.rate_pct).toFixed(1)}%`}</span> {rate.currency}
        </p>
      ))}
      <ul className="divide-y divide-line border-y border-line">
        {body.groups.map((group) => (
          <li key={group.group.key} className="py-2">
            {group.group.name} · {group.movements}
            <span className="text-ink-muted"> · {group.reasons.map((reason) => reason.reason_code).join(", ")}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ExpiryBody({ body, locale }: { body: Expiry; locale: string }) {
  const copy = useMessages().insights;
  return (
    <div className="space-y-3 text-sm">
      <ul className="divide-y divide-line border-y border-line">
        {body.buckets.map((bucket) => (
          <li key={bucket.up_to_days} className="flex justify-between py-2">
            <span>{bucket.up_to_days}</span>
            <span className="font-mono">
              {bucket.lots} · {money(bucket.money, locale)}
            </span>
          </li>
        ))}
      </ul>
      <p>
        {copy.expiry}: <span className="font-mono">{body.expired.lots}</span>
        <span className="text-ink-muted"> · {body.no_expiry_lots}</span>
      </p>
      <ul className="divide-y divide-line border-y border-line">
        {body.lots.slice(0, 30).map((lot) => (
          <li key={lot.lot_code} className="flex justify-between py-2">
            <span>
              {lot.lot_code} · {lot.place.item_code}
            </span>
            <span className="font-mono">
              {lot.days_left} · {lot.status}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
