"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useSelectedBin } from "@/components/AppProviders";
import { useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";
import { insightLinkAllowed } from "@/lib/modules";
import type { ConsumptionTracking, TrackingRow } from "@/lib/types";

type Summary = {
  above: number;
  below: number;
  stock_outs: number;
  rows: number;
};

function alertHref(row: TrackingRow): string {
  const item = `item_id=${row.item_id}&site_id=${row.site_id}`;
  if (row.ordered?.status === "above" || row.ordered?.status === "below") {
    return `/procurement?tab=orders&${item}&status=open`;
  }
  if (row.received?.status === "above") return `/ledger?${item}&movement_type=receipt`;
  if (row.received?.status === "below") return `/procurement?tab=orders&${item}&status=CONFIRMED,PARTIALLY_RECEIVED`;
  return `/ledger?${item}&movement_type=consumption`;
}

export function PanelTriage() {
  const copy = useMessages().insights;
  const { auth, settings } = useSelectedBin();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [rows, setRows] = useState<TrackingRow[]>([]);

  useEffect(() => {
    let live = true;
    apiFetch<Summary>("consumption-tracking/summary")
      .then((found) => {
        if (live) setSummary(found);
      })
      .catch(() => {
        if (live) setSummary(null);
      });
    apiFetch<ConsumptionTracking>("consumption-tracking", { searchParams: { alerts_only: "true", limit: "8" } })
      .then((found) => {
        if (live) setRows(found.items);
      })
      .catch(() => {
        if (live) setRows([]);
      });
    return () => {
      live = false;
    };
  }, []);

  const line = copy.panelSummary
    .replace("{above}", String(summary?.above ?? "…"))
    .replace("{below}", String(summary?.below ?? "…"))
    .replace("{stockOuts}", String(summary?.stock_outs ?? "…"));

  return (
    <section className="space-y-3" aria-labelledby="home-balance-heading">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="home-balance-heading" className="text-lg font-semibold text-ink">
          {copy.panelAlerts}
        </h2>
        <Link href="/insights/balance" className="underline text-sm text-teal">
          {copy.openBalance}
        </Link>
      </div>
      <p className="text-sm text-ink-muted text-pretty">{line}</p>
      {rows.length === 0 ? (
        <p className="vp-panel text-sm text-ink-muted">{copy.panelQuiet}</p>
      ) : (
        <ul className="divide-y divide-line border-y border-line">
          {rows.map((row) => {
            const href = alertHref(row);
            return (
              <li key={`${row.item_id}-${row.site_id}`} className="flex flex-wrap items-baseline justify-between gap-2 py-2 text-sm">
                <span>
                  {row.item_code} · {row.site_code}
                </span>
                {insightLinkAllowed(href, auth, settings) ? (
                  <Link href={href} className="underline text-teal">
                    {copy.openItem}
                  </Link>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
