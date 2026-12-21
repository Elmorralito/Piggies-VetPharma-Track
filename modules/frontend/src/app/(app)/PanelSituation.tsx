"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { createQueryKeys } from "@papita/web-core";
import { useQuery } from "@tanstack/react-query";

import { useSelectedBin } from "@/components/AppProviders";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";

type Place = {
  item_id: string;
  item_code: string;
  item_name: string;
  site_id: string;
  site_code: string;
  barn_id: string;
  barn_code: string;
  barn_name: string;
  quantity_uom: string;
};

type StockRow = {
  place: Place;
  on_hand: string;
  cover_days: string | null;
  status: string;
};

type StockBody = {
  rows: StockRow[];
  places: number;
};

const link = "underline underline-offset-2 text-teal hover:text-teal-deep";

const STATUS_TONE: Record<string, string> = {
  ok: "text-ink",
  excess: "text-warn",
  at_risk: "text-warn",
  stock_out: "text-block",
};

/** On-hand + cover by site or barn for the operational Panel (strategy §7.1 / AC2). */
export function PanelSituation() {
  const copy = useMessages().insights;
  const { locale } = useLocale();
  const { auth } = useSelectedBin();
  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const [grain, setGrain] = useState<"site" | "barn">("site");

  const situationQuery = useQuery({
    queryKey: [...keys.resource("insights-stock").list(), grain],
    queryFn: () =>
      apiFetch<StockBody>("insights/stock", {
        searchParams: { group_by: grain, limit: "12" },
      }),
  });
  const rows = situationQuery.data?.rows ?? [];
  const ready = !situationQuery.isPending;
  const failed = situationQuery.isError;

  const tag = locale === "es_LATAM" ? "es-CO" : "en-US";
  const qty = (value: string | null) =>
    value == null || value === ""
      ? "—"
      : new Intl.NumberFormat(tag, { maximumFractionDigits: 1 }).format(Number(value));
  const statusLabel = (status: string) => {
    const labels: Record<string, string> = {
      ok: copy.statusOk,
      excess: copy.excess,
      at_risk: copy.atRisk,
      stock_out: copy.stockOut,
    };
    return labels[status] ?? status;
  };

  return (
    <section
      className="space-y-3"
      aria-labelledby="home-situation-heading"
      data-report-pending={ready ? undefined : "true"}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="home-situation-heading" className="text-lg font-semibold text-ink">
          {copy.situationTitle}
        </h3>
        <div className="flex gap-3 text-sm" role="group" aria-label={copy.situationTitle}>
          <button
            type="button"
            className={grain === "site" ? "font-semibold text-ink" : link}
            aria-pressed={grain === "site"}
            onClick={() => setGrain("site")}
          >
            {copy.situationBySite}
          </button>
          <button
            type="button"
            className={grain === "barn" ? "font-semibold text-ink" : link}
            aria-pressed={grain === "barn"}
            onClick={() => setGrain("barn")}
          >
            {copy.situationByBarn}
          </button>
          <Link href={`/insights/stock?group_by=${grain}`} className={link}>
            {copy.situationOpenStock}
          </Link>
        </div>
      </div>
      {!ready ? (
        <p className="vp-panel text-sm text-ink-muted">{copy.loading}</p>
      ) : failed ? (
        <p className="vp-panel text-sm text-ink-muted">{copy.loadFailedTitle}</p>
      ) : rows.length === 0 ? (
        <p className="vp-panel text-sm text-ink-muted">{copy.situationEmpty}</p>
      ) : (
        <div className="overflow-x-auto border border-line/70">
          <table className="w-full text-sm">
            <thead className="bg-surface-sunken text-left">
              <tr>
                <th scope="col" className="px-2.5 py-2 font-medium">
                  {copy.product}
                </th>
                <th scope="col" className="px-2.5 py-2 font-medium">
                  {grain === "barn" ? copy.barn : copy.site}
                </th>
                <th scope="col" className="px-2.5 py-2 font-medium text-right">
                  {copy.onHand}
                </th>
                <th scope="col" className="px-2.5 py-2 font-medium text-right">
                  {copy.coverDays}
                </th>
                <th scope="col" className="px-2.5 py-2 font-medium">
                  {copy.status}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((row) => (
                <tr key={`${row.place.item_id}-${row.place.site_id}-${row.place.barn_id}`}>
                  <td className="px-2.5 py-2">
                    <Link href={`/catalog/items/${row.place.item_id}`} className={link}>
                      {row.place.item_code}
                    </Link>{" "}
                    <span className="text-ink-muted">{row.place.item_name}</span>
                  </td>
                  <td className="px-2.5 py-2 text-ink-muted">
                    {grain === "barn"
                      ? `${row.place.barn_code} · ${row.place.barn_name}`
                      : row.place.site_code}
                  </td>
                  <td className="px-2.5 py-2 text-right tabular-nums">
                    {qty(row.on_hand)}{" "}
                    <span className="text-ink-muted">{row.place.quantity_uom}</span>
                  </td>
                  <td className="px-2.5 py-2 text-right tabular-nums">{qty(row.cover_days)}</td>
                  <td className={`px-2.5 py-2 font-medium ${STATUS_TONE[row.status] ?? "text-ink"}`}>
                    {statusLabel(row.status)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
