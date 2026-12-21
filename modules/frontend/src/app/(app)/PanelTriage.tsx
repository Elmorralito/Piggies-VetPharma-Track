"use client";

import Link from "next/link";
import { useMemo } from "react";
import { createQueryKeys } from "@papita/web-core";
import { useQuery } from "@tanstack/react-query";

import { useSelectedBin } from "@/components/AppProviders";
import { KpiExplainer } from "@/components/KpiExplainer";
import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";
import { getInsightsDisplayConfig } from "@/lib/insightsAdmin";
import {
  bandAlertDeepLinks,
  compareAlertRows,
  panelFourthCard,
  resolveGuidanceKey,
  type BandMetric,
  type GuidanceKey,
} from "@/lib/insightsTriage";
import { MODULE_ACCESS, insightLinkAllowed, moduleAccessDecision } from "@/lib/modules";
import type { ConsumptionTracking, TrackedMetric } from "@/lib/types";

const DEFAULT_PANEL_CARDS = [
  "alerts_above",
  "alerts_below",
  "stock_outs",
  "replenishment_or_baseline",
] as const;

type Summary = {
  above: number;
  below: number;
  stock_outs: number;
  rows: number;
  insufficient_history: number;
  replenishment_drafts: number | null;
};

const METRICS: BandMetric[] = ["ordered", "received", "consumed", "consumption_purchase_ratio"];

type ExpiryLot = {
  lot_code: string;
  days_left: number;
  status: string;
  quantity: string;
  up_to_days: number | null;
  place: { item_id: string; item_code: string; site_id: string; site_code: string; quantity_uom: string };
  money?: { currency: string; amount: string }[];
};

type ExpiryBody = {
  buckets: { up_to_days: number; lots: number; money?: { currency: string; amount: string }[] }[];
  lots: ExpiryLot[];
};

const TONE = { above: "text-block", below: "text-warn" } as const;

const link = "underline underline-offset-2 text-teal hover:text-teal-deep";

function flagged(metric: TrackedMetric | undefined): metric is TrackedMetric & { status: "above" | "below" } {
  return Boolean(metric && (metric.status === "above" || metric.status === "below"));
}

function ActionLink({
  href,
  label,
  allowed,
  denied,
}: {
  href: string;
  label: string;
  allowed: boolean;
  denied: string;
}) {
  if (allowed) {
    return (
      <Link href={href} className={link}>
        {label}
      </Link>
    );
  }
  return <span className="text-ink-muted">{denied}</span>;
}

export function PanelTriage() {
  const t = useMessages();
  const copy = t.insights;
  const tt = t.tracking;
  const { locale } = useLocale();
  const { auth, settings } = useSelectedBin();
  const keys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const canSeeExpiry =
    settings.compliance_module_enabled &&
    moduleAccessDecision(MODULE_ACCESS.insights, auth, settings) === "allowed";

  const triageQuery = useQuery({
    queryKey: [...keys.resource("panel-triage").list(), canSeeExpiry],
    queryFn: async () => {
      const expiry = canSeeExpiry
        ? apiFetch<ExpiryBody>("insights/expiry", {
            searchParams: { limit: "8", lot_status: "expiring" },
          }).catch(() => null)
        : Promise.resolve(null);
      const [foundSummary, foundRows, display, foundExpiry] = await Promise.all([
        apiFetch<Summary>("consumption-tracking/summary").catch(() => null),
        apiFetch<ConsumptionTracking>("consumption-tracking", {
          searchParams: { alerts_only: "true", limit: "8" },
        }).catch(() => null),
        getInsightsDisplayConfig().catch(() => null),
        expiry,
      ]);
      const first = foundExpiry?.buckets[0];
      const soon =
        first && first.lots > 0
          ? foundExpiry.lots.filter((lot) => lot.status === "expiring" && lot.up_to_days === first.up_to_days)
          : [];
      return {
        summary: foundSummary,
        rows: [...(foundRows?.items ?? [])].sort(compareAlertRows),
        panelCards: display?.panel_kpi_cards?.length ? display.panel_kpi_cards : [...DEFAULT_PANEL_CARDS],
        expiryLots: soon,
        expiryDays: first && first.lots > 0 ? first.up_to_days : null,
        expiryTotal: first && first.lots > soon.length ? first.lots : 0,
      };
    },
  });

  const summary = triageQuery.data?.summary ?? null;
  const rows = triageQuery.data?.rows ?? [];
  const ready = !triageQuery.isPending;
  const panelCards = triageQuery.data?.panelCards ?? [...DEFAULT_PANEL_CARDS];
  const expiryLots = triageQuery.data?.expiryLots ?? [];
  const expiryDays = triageQuery.data?.expiryDays ?? null;
  const expiryTotal = triageQuery.data?.expiryTotal ?? 0;

  const showCard = (code: string) => panelCards.includes(code);

  const tag = locale === "es_LATAM" ? "es-CO" : "en-US";
  const qty = (value: string | null) =>
    value == null ? "—" : new Intl.NumberFormat(tag, { maximumFractionDigits: 1 }).format(Number(value));
  const count = (template: string, n: number | undefined) =>
    template.replace("{n}", n == null ? "…" : qty(String(n)));
  const metricLabel: Record<BandMetric, string> = {
    ordered: tt.colOrdered,
    received: tt.colReceived,
    consumed: tt.colConsumed,
    consumption_purchase_ratio: tt.colRatio,
  };
  const guidanceText = (key: GuidanceKey): string => {
    const lookback = String(settings.tracking_lookback_periods);
    const granularity =
      settings.tracking_granularity === "week" ? copy.guidanceWeek : copy.guidanceMonth;
    return copy.guidance[key]
      .replaceAll("{lookback}", lookback)
      .replaceAll("{granularity}", granularity);
  };

  const fourth = useMemo(
    () =>
      summary
        ? panelFourthCard({
            replenishment_drafts: summary.replenishment_drafts,
            insufficient_history: summary.insufficient_history,
          })
        : null,
    [summary],
  );

  const actionLabel = (labelKey: "primary" | "secondary" | "replenishment" | "admin", href: string) => {
    if (labelKey === "replenishment") return copy.panelOpenReplenishment;
    if (href.startsWith("/insights/balance")) return copy.panelViewBalance;
    if (href.startsWith("/procurement")) return copy.openOrders;
    if (href.startsWith("/ledger")) return copy.panelOpenLedger;
    if (href.startsWith("/transfers")) return copy.panelOpenTransfers;
    if (href.startsWith("/stock/consume")) return copy.panelOpenConsume;
    if (href.startsWith("/catalog")) return copy.panelOpenCatalog;
    return copy.panelViewBalance;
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
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        {showCard("alerts_above") ? (
          <span className="inline-flex items-center gap-1.5">
            <Link href="/insights/balance?alerts=1" className={link}>
              {count(copy.panelAboveNow, summary?.above)}
            </Link>
            <KpiExplainer
              slug="dashboard"
              sectionId="kpis"
              fieldName="Above band"
              label={count(copy.panelAboveNow, summary?.above)}
            />
          </span>
        ) : null}
        {showCard("alerts_below") ? (
          <span className="inline-flex items-center gap-1.5">
            <Link href="/insights/balance?alerts=1&period=previous" className={link}>
              {count(copy.panelBelowLast, summary?.below)}
            </Link>
            <KpiExplainer
              slug="dashboard"
              sectionId="kpis"
              fieldName="Below band (last period)"
              label={count(copy.panelBelowLast, summary?.below)}
            />
          </span>
        ) : null}
        {showCard("stock_outs") ? (
          <span className="inline-flex items-center gap-1.5">
            <Link href="/insights/stock" className={link}>
              {count(copy.panelStockOuts, summary?.stock_outs)}
            </Link>
            <KpiExplainer
              slug="dashboard"
              sectionId="kpis"
              fieldName="Out of stock"
              label={count(copy.panelStockOuts, summary?.stock_outs)}
            />
          </span>
        ) : null}
        {fourth &&
        (showCard("replenishment_or_baseline") ||
          (fourth.kind === "baseline" && showCard("insufficient_history"))) ? (
          <span className="inline-flex items-center gap-1.5">
            <Link href={fourth.href} className={link}>
              {count(fourth.kind === "drafts" ? copy.panelDraftsPending : copy.panelNoBaseline, fourth.count)}
            </Link>
            <KpiExplainer
              slug="dashboard"
              sectionId="kpis"
              fieldName={fourth.kind === "drafts" ? "Waiting approval" : "No baseline yet"}
              label={count(
                fourth.kind === "drafts" ? copy.panelDraftsPending : copy.panelNoBaseline,
                fourth.count,
              )}
            />
          </span>
        ) : null}
      </div>
      {rows.length === 0 && expiryLots.length === 0 && expiryTotal === 0 ? (
        <p className="vp-panel text-sm text-ink-muted">{copy.panelQuiet}</p>
      ) : (
        <ul className="divide-y divide-line border-y border-line">
          {rows.map((row) => {
            const links = bandAlertDeepLinks(row, settings.replenishment_module_enabled);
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
                      const guidanceKey = resolveGuidanceKey(key, metric.status);
                      return (
                        <li key={key} className="text-ink-muted">
                          <span className={`font-medium ${TONE[metric.status]}`}>
                            {metricLabel[key]} ·{" "}
                            {metric.status === "above" ? tt.statusAbove : tt.statusBelow}
                          </span>{" "}
                          {copy.panelExpected
                            .replace("{current}", qty(metric.current))
                            .replace("{lower}", qty(metric.lower))
                            .replace("{upper}", qty(metric.upper))
                            .replaceAll(
                              "{uom}",
                              key === "consumption_purchase_ratio"
                                ? t.feedStorage.ratioUnitless
                                : row.quantity_uom,
                            )}
                          {guidanceKey ? (
                            <span className="block text-pretty">{guidanceText(guidanceKey)}</span>
                          ) : null}
                        </li>
                      );
                    })}
                  </ul>
                </div>
                <div className="flex flex-wrap gap-x-4 gap-y-1">
                  {links.map((item) => (
                    <ActionLink
                      key={`${item.labelKey}-${item.href}`}
                      href={item.href}
                      label={actionLabel(item.labelKey, item.href)}
                      allowed={insightLinkAllowed(item.href, auth, settings)}
                      denied={copy.panelActionUnavailable}
                    />
                  ))}
                </div>
              </li>
            );
          })}
          {expiryLots.map((lot) => {
            const money = lot.money?.[0];
            const value = money
              ? `${new Intl.NumberFormat(tag, { style: "currency", currency: money.currency }).format(Number(money.amount))}`
              : `${qty(lot.quantity)} ${lot.place.quantity_uom}`;
            const days = String(expiryDays ?? lot.up_to_days ?? lot.days_left);
            const transferHref = `/transfers?item_id=${lot.place.item_id}&source_site_id=${lot.place.site_id}`;
            const consumeHref = `/stock/consume?item_id=${lot.place.item_id}`;
            return (
              <li key={`expiring-${lot.lot_code}`} className="space-y-1.5 py-3 text-sm">
                <p>
                  <span className="font-semibold text-ink">{lot.place.item_code}</span>{" "}
                  <span className="text-ink-muted">
                    {lot.lot_code} · {lot.place.site_code}
                  </span>
                </p>
                <p className="text-ink-muted text-pretty">
                  {copy.guidance.expiring.replace("{value}", value).replace("{days}", days)}
                </p>
                <div className="flex flex-wrap gap-x-4 gap-y-1">
                  <ActionLink
                    href={transferHref}
                    label={copy.panelOpenTransfers}
                    allowed={insightLinkAllowed(transferHref, auth, settings)}
                    denied={copy.panelActionUnavailable}
                  />
                  <ActionLink
                    href={consumeHref}
                    label={copy.panelOpenConsume}
                    allowed={insightLinkAllowed(consumeHref, auth, settings)}
                    denied={copy.panelActionUnavailable}
                  />
                </div>
              </li>
            );
          })}
          {expiryTotal > 0 ? (
            <li className="py-3 text-sm">
              <ActionLink
                href="/insights/expiry"
                label={copy.panelMoreExpiring.replace("{n}", String(expiryTotal))}
                allowed={insightLinkAllowed("/insights/expiry", auth, settings)}
                denied={copy.panelActionUnavailable}
              />
            </li>
          ) : null}
        </ul>
      )}
    </section>
  );
}
