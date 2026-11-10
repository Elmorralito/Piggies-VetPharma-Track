"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";
import { insightLinkAllowed } from "@/lib/modules";
import type { ConsumptionTracking, TrackedMetric, TrackingRow } from "@/lib/types";

type Summary = {
  above: number;
  below: number;
  stock_outs: number;
  rows: number;
};

type MetricKey = "ordered" | "received" | "consumed";

const METRICS: MetricKey[] = ["ordered", "received", "consumed"];

const TONE = { above: "text-block", below: "text-warn" } as const;

const link = "underline underline-offset-2 text-teal hover:text-teal-deep";

function flagged(metric: TrackedMetric): metric is TrackedMetric & { status: "above" | "below" } {
  return metric.status === "above" || metric.status === "below";
}

function balanceHref(row: TrackingRow): string {
  const period = row.period_complete ? "previous" : "current";
  return `/insights/balance?item_id=${row.item_id}&site_id=${row.site_id}&period=${period}`;
}

/** Procurement view that explains an order or receipt alert; consumption alerts have none. */
function ordersHref(row: TrackingRow): string | null {
  const place = `item_id=${row.item_id}&site_id=${row.site_id}`;
  if (flagged(row.ordered)) return `/procurement?tab=orders&${place}&status=open`;
  if (row.received.status === "below") {
    return `/procurement?tab=orders&${place}&status=CONFIRMED,PARTIALLY_RECEIVED`;
  }
  return null;
}

export function PanelTriage() {
  const t = useMessages();
  const copy = t.insights;
  const tt = t.tracking;
  const { locale } = useLocale();
  const { auth, settings } = useSelectedBin();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [rows, setRows] = useState<TrackingRow[]>([]);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let live = true;
    Promise.all([
      apiFetch<Summary>("consumption-tracking/summary").catch(() => null),
      apiFetch<ConsumptionTracking>("consumption-tracking", { searchParams: { alerts_only: "true", limit: "8" } }).catch(
        () => null,
      ),
    ]).then(([foundSummary, foundRows]) => {
      if (!live) return;
      setSummary(foundSummary);
      setRows(foundRows?.items ?? []);
      setReady(true);
    });
    return () => {
      live = false;
    };
  }, []);

  const tag = locale === "es_LATAM" ? "es-CO" : "en-US";
  const qty = (value: string | null) =>
    value == null ? "—" : new Intl.NumberFormat(tag, { maximumFractionDigits: 1 }).format(Number(value));
  const count = (template: string, n: number | undefined) => template.replace("{n}", n == null ? "…" : qty(String(n)));
  const metricLabel: Record<MetricKey, string> = {
    ordered: tt.colOrdered,
    received: tt.colReceived,
    consumed: tt.colConsumed,
  };

  return (
    <section
      className="space-y-3"
      aria-labelledby="home-balance-heading"
      data-report-pending={ready ? undefined : "true"}
    >
      <h3 id="home-balance-heading" className="text-lg font-semibold text-ink">
        {copy.panelAlerts}
      </h3>
      <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
        <Link href="/insights/balance?alerts=1" className={link}>
          {count(copy.panelAboveNow, summary?.above)}
        </Link>
        <Link href="/insights/balance?alerts=1&period=previous" className={link}>
          {count(copy.panelBelowLast, summary?.below)}
        </Link>
        <Link href="/insights/stock" className={link}>
          {count(copy.panelStockOuts, summary?.stock_outs)}
        </Link>
      </p>
      {rows.length === 0 ? (
        <p className="vp-panel text-sm text-ink-muted">{copy.panelQuiet}</p>
      ) : (
        <ul className="divide-y divide-line border-y border-line">
          {rows.map((row) => {
            const orders = ordersHref(row);
            return (
              <li key={`${row.item_id}-${row.site_id}`} className="space-y-1.5 py-3 text-sm">
                <div className="min-w-0 space-y-1">
                  <p>
                    <span className="font-semibold text-ink">{row.item_code}</span>{" "}
                    <span className="text-ink-muted">
                      {row.item_name} · {row.site_name}
                    </span>
                  </p>
                  <ul className="space-y-0.5">
                    {METRICS.map((key) => {
                      const metric = row[key];
                      if (!flagged(metric)) return null;
                      return (
                        <li key={key} className="text-ink-muted">
                          <span className={`font-medium ${TONE[metric.status]}`}>
                            {metricLabel[key]} · {metric.status === "above" ? tt.statusAbove : tt.statusBelow}
                          </span>{" "}
                          {copy.panelExpected
                            .replace("{current}", qty(metric.current))
                            .replace("{lower}", qty(metric.lower))
                            .replace("{upper}", qty(metric.upper))
                            .replaceAll("{uom}", row.quantity_uom)}
                        </li>
                      );
                    })}
                  </ul>
                </div>
                <div className="flex gap-4">
                  <Link href={balanceHref(row)} className={link}>
                    {copy.panelViewBalance}
                  </Link>
                  {orders && insightLinkAllowed(orders, auth, settings) ? (
                    <Link href={orders} className={link}>
                      {copy.openOrders}
                    </Link>
                  ) : null}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
