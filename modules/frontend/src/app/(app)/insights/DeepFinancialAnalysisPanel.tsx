"use client";

import Link from "next/link";

import { useMessages } from "@/i18n/LocaleProvider";

import type { AiTriageDeepLink } from "./AiTriagePanel";

export type FinancialAspectScore = {
  aspect: string;
  label: "positive" | "negative" | "no signal";
  prob_positive: string;
  prob_negative: string;
  prob_no_signal: string;
  confidence: string;
};

export type LocationAnalysisSlice = {
  site_id?: string | null;
  site_code?: string | null;
  site_name?: string | null;
  health_status: "critical" | "watch" | "healthy";
  overall_sentiment: FinancialAspectScore;
  aspects: FinancialAspectScore[];
  executive_summary: string;
};

export type MoneyAmount = {
  currency: string;
  amount: string;
};

export type FinancialInsightItem = {
  insight_id: string;
  category: string;
  aspect: string;
  sentiment: "positive" | "negative" | "no signal";
  confidence: string;
  site_code?: string | null;
  headline: string;
  narrative: string;
  impact_money?: MoneyAmount[] | null;
};

export type InferredAlert = {
  alert_id: string;
  severity: "info" | "warning" | "critical";
  category: string;
  guidance_key: string;
  title: string;
  explanation: string;
  recommended_action: string;
  exposure_money?: MoneyAmount[] | null;
  deep_links: AiTriageDeepLink[];
};

export type DeepFinancialAnalysisPayload = {
  source: string;
  degraded: boolean;
  degraded_reason?: string | null;
  consensus_status: "confirmed_critical" | "confirmed_warning" | "divergent_watch" | "healthy";
  ensemble_risk_score: string;
  primary_bottleneck: string;
  recommended_disposition: string;
  escalate_noul: string;
  tenant_analysis: LocationAnalysisSlice;
  site_analyses: LocationAnalysisSlice[];
  insights: FinancialInsightItem[];
  alerts: InferredAlert[];
  cached: boolean;
  latency_ms: number;
};

function consensusClass(status: DeepFinancialAnalysisPayload["consensus_status"]): string {
  if (status === "confirmed_critical") return "border-danger/40 bg-danger/10 text-danger";
  if (status === "confirmed_warning" || status === "divergent_watch") {
    return "border-amber-500/40 bg-amber-500/10 text-amber-800 dark:text-amber-200";
  }
  return "border-teal/40 bg-teal-soft text-teal-deep";
}

function consensusText(
  status: DeepFinancialAnalysisPayload["consensus_status"],
  copy: ReturnType<typeof useMessages>["insights"],
): string {
  if (status === "confirmed_critical") return copy.aiConsensusCritical;
  if (status === "confirmed_warning") return copy.aiConsensusWarning;
  if (status === "divergent_watch") return copy.aiConsensusDivergent;
  return copy.aiConsensusHealthy;
}

function fmtMoneyList(items?: MoneyAmount[] | null): string | null {
  if (!items || items.length === 0) return null;
  return items.map((m) => `${m.amount} ${m.currency}`).join(" · ");
}

function AspectMatrix({ slice }: { slice: LocationAnalysisSlice }) {
  const all = [...slice.aspects, slice.overall_sentiment];
  return (
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
      {all.map((a) => (
        <div key={a.aspect} className="border border-line/70 bg-surface p-2.5 text-xs space-y-1">
          <div className="flex items-center justify-between gap-1">
            <span className="font-medium text-ink capitalize truncate">{a.aspect}</span>
            <span className="uppercase text-[11px] font-semibold text-ink-muted">{a.label}</span>
          </div>
          <div className="flex justify-between tabular-nums text-[11px] text-ink-muted">
            <span>+{Math.round(Number(a.prob_positive) * 100)}%</span>
            <span>−{Math.round(Number(a.prob_negative) * 100)}%</span>
            <span>○{Math.round(Number(a.prob_no_signal) * 100)}%</span>
          </div>
        </div>
      ))}
    </div>
  );
}

export function DeepFinancialAnalysisPanel({
  data,
  onDismiss,
}: {
  data: DeepFinancialAnalysisPayload;
  onDismiss: () => void;
}) {
  const t = useMessages();
  const copy = t.insights;

  return (
    <section
      aria-label={copy.aiDeepAnalysisTitle}
      className="vp-print-hide border border-line bg-surface-subtle/60 p-4 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-semibold text-ink">{copy.aiDeepAnalysisTitle}</h2>
          <span
            className={`inline-flex items-center border px-2 py-0.5 text-xs font-semibold ${consensusClass(data.consensus_status)}`}
          >
            {consensusText(data.consensus_status, copy)}
          </span>
          <span className="inline-flex items-center border border-line px-2 py-0.5 text-xs text-ink-muted">
            {data.degraded ? copy.aiFallbackBadge : data.source}
          </span>
          {data.cached && !data.degraded ? (
            <span className="inline-flex items-center border border-line px-2 py-0.5 text-xs text-ink-muted">
              {copy.aiCachedBadge}
            </span>
          ) : null}
          <span className="text-xs text-ink-muted">{data.latency_ms} ms</span>
        </div>
        <button
          type="button"
          onClick={onDismiss}
          className="border border-line px-2.5 py-1 text-xs font-medium text-ink-muted hover:text-ink"
        >
          {copy.aiDismiss}
        </button>
      </div>

      <p className="text-xs text-ink-muted">{data.tenant_analysis.executive_summary}</p>
      <AspectMatrix slice={data.tenant_analysis} />

      {data.site_analyses.length > 0 ? (
        <div className="space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
            {copy.aiDistressedSites}
          </h3>
          {data.site_analyses.map((site) => (
            <div key={site.site_id ?? site.site_code} className="border border-line/70 bg-surface p-3 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-ink">
                  {site.site_code} · {site.site_name}
                </span>
                <span className="text-ink-muted">{site.executive_summary}</span>
              </div>
              <AspectMatrix slice={site} />
            </div>
          ))}
        </div>
      ) : null}

      {data.insights.length > 0 ? (
        <div className="grid gap-3 sm:grid-cols-2">
          {data.insights.map((ins) => {
            const impact = fmtMoneyList(ins.impact_money);
            return (
              <div key={ins.insight_id} className="border border-line/70 bg-surface p-3 text-xs space-y-1">
                <p className="font-semibold text-ink">{ins.headline}</p>
                <p className="text-ink-muted">{ins.narrative}</p>
                {impact ? <p className="font-mono text-ink">{impact}</p> : null}
              </div>
            );
          })}
        </div>
      ) : null}

      {data.alerts.length > 0 ? (
        <div className="space-y-2">
          {data.alerts.map((alert) => {
            const exposure = fmtMoneyList(alert.exposure_money);
            return (
              <div key={alert.alert_id} className="border border-line/70 bg-surface p-3 text-xs space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-ink">{alert.title}</span>
                  <span className="uppercase text-[11px] text-ink-muted">{alert.severity}</span>
                </div>
                <p className="text-ink-muted">{alert.explanation}</p>
                <p className="text-ink">{alert.recommended_action}</p>
                {exposure ? <p className="font-mono text-ink">{exposure}</p> : null}
                {alert.deep_links.length > 0 ? (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {alert.deep_links.map((link) => (
                      <Link
                        key={`${alert.alert_id}:${link.href}`}
                        href={link.href}
                        className="border border-teal/50 bg-teal-soft/50 px-2 py-0.5 text-teal-deep hover:bg-teal-soft"
                      >
                        {link.label_key === "replenishment"
                          ? copy.aiLinkReplenishment
                          : link.label_key === "secondary"
                            ? copy.aiLinkSecondary
                            : link.label_key === "admin"
                              ? copy.aiLinkAdmin
                              : copy.aiLinkPrimary}{" "}
                        → {link.href}
                      </Link>
                    ))}
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      ) : null}
    </section>
  );
}
