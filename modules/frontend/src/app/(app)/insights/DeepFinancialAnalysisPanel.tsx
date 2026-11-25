"use client";

import Link from "next/link";

import { useMessages } from "@/i18n/LocaleProvider";

import type { AiTriageDeepLink } from "./AiTriagePanel";
import {
  aspectLabel,
  bottleneckDeepLinks,
  bottleneckLabel,
  dispositionLabel,
} from "./aiTriageLabels";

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

type InsightsCopy = ReturnType<typeof useMessages>["insights"];

function labelMaps(copy: InsightsCopy) {
  return {
    aiBottlenecks: copy.aiBottlenecks,
    aiDispositions: copy.aiDispositions,
    aiAspects: copy.aiAspects,
  };
}

function consensusText(
  status: DeepFinancialAnalysisPayload["consensus_status"],
  copy: InsightsCopy,
): string {
  if (status === "confirmed_critical") return copy.aiConsensusCritical;
  if (status === "confirmed_warning") return copy.aiConsensusWarning;
  if (status === "divergent_watch") return copy.aiConsensusDivergent;
  return copy.aiConsensusHealthy;
}

function sentimentLabel(
  label: FinancialAspectScore["label"] | FinancialInsightItem["sentiment"],
  copy: InsightsCopy,
): string {
  if (label === "positive") return copy.aiSentimentPositive;
  if (label === "negative") return copy.aiSentimentNegative;
  return copy.aiSentimentNoSignal;
}

function severityLabel(severity: InferredAlert["severity"], copy: InsightsCopy): string {
  if (severity === "critical") return copy.aiSeverityCritical;
  if (severity === "warning") return copy.aiSeverityWarning;
  return copy.aiSeverityInfo;
}

function healthLabel(status: LocationAnalysisSlice["health_status"], copy: InsightsCopy): string {
  if (status === "critical") return copy.aiConsensusCritical;
  if (status === "watch") return copy.aiConsensusDivergent;
  return copy.aiConsensusHealthy;
}

function fmtMoney(amount: string, currency: string): string | null {
  const n = Number(amount);
  if (!Number.isFinite(n) || Math.abs(n) < 1e-9) return null;
  const abs = Math.abs(n);
  const digits = abs >= 1000 ? 0 : abs >= 1 ? 2 : 4;
  return `${n.toLocaleString(undefined, {
    minimumFractionDigits: 0,
    maximumFractionDigits: digits,
  })} ${currency}`;
}

function fmtMoneyList(items?: MoneyAmount[] | null): string | null {
  if (!items || items.length === 0) return null;
  const parts = items
    .map((m) => fmtMoney(m.amount, m.currency))
    .filter((v): v is string => Boolean(v));
  return parts.length > 0 ? parts.join(" · ") : null;
}

function pct(value: string | number): number {
  const n = Math.round(Number(value) * 100);
  if (!Number.isFinite(n)) return 0;
  return Math.max(0, Math.min(100, n));
}

function isMachineSummary(text: string): boolean {
  return /Consensus\s*=|Primary bottleneck\s*=|\brisk\s*=/i.test(text);
}

function deepLinkLabel(labelKey: string, copy: InsightsCopy): string {
  if (labelKey === "replenishment") return copy.aiLinkReplenishment;
  if (labelKey === "secondary") return copy.aiLinkSecondary;
  if (labelKey === "admin") return copy.aiLinkAdmin;
  return copy.aiLinkPrimary;
}

function AspectCard({
  aspect,
  copy,
  featured = false,
}: {
  aspect: FinancialAspectScore;
  copy: InsightsCopy;
  featured?: boolean;
}) {
  const maps = labelMaps(copy);
  const pos = pct(aspect.prob_positive);
  const neg = pct(aspect.prob_negative);
  const none = pct(aspect.prob_no_signal);
  const conf = pct(aspect.confidence);
  const barTotal = pos + neg + none || 1;
  const name = aspectLabel(aspect.aspect, maps);
  const tone = sentimentLabel(aspect.label, copy);

  return (
    <div
      className={`vp-deep-aspect${featured ? " vp-deep-aspect--featured" : ""}`}
      data-label={aspect.label === "no signal" ? "no-signal" : aspect.label}
    >
      <div className="vp-deep-aspect__head">
        <span className="vp-deep-aspect__name">{name}</span>
        <span className="vp-deep-aspect__label">{tone}</span>
      </div>
      <div
        className="vp-deep-prob"
        role="img"
        aria-label={`${name}: ${tone} · +${pos}% −${neg}% ○${none}%`}
      >
        <span className="vp-deep-prob__pos" style={{ width: `${(pos / barTotal) * 100}%` }} />
        <span className="vp-deep-prob__neg" style={{ width: `${(neg / barTotal) * 100}%` }} />
        <span className="vp-deep-prob__none" style={{ width: `${(none / barTotal) * 100}%` }} />
      </div>
      <div className="vp-deep-aspect__meta">
        <span>+{pos}%</span>
        <span>−{neg}%</span>
        <span>○{none}%</span>
        <span className="vp-deep-aspect__conf">
          {copy.aiConfidenceShort} {conf}%
        </span>
      </div>
    </div>
  );
}

function AspectMatrix({
  slice,
  copy,
  overallOnly = false,
}: {
  slice: LocationAnalysisSlice;
  copy: InsightsCopy;
  overallOnly?: boolean;
}) {
  if (overallOnly) {
    return (
      <div className="vp-deep-aspect-grid vp-deep-aspect-grid--compact">
        <AspectCard aspect={slice.overall_sentiment} copy={copy} featured />
      </div>
    );
  }
  return (
    <div className="vp-deep-aspect-grid">
      <AspectCard aspect={slice.overall_sentiment} copy={copy} featured />
      {slice.aspects.map((a) => (
        <AspectCard key={a.aspect} aspect={a} copy={copy} />
      ))}
    </div>
  );
}

export function DeepFinancialAnalysisPanel({
  data,
  onDismiss,
  biCoupled = false,
}: {
  data: DeepFinancialAnalysisPayload;
  onDismiss: () => void;
  /** When true, results were written through to Superset v_bi_ai_assessments and the embed refreshed. */
  biCoupled?: boolean;
}) {
  const t = useMessages();
  const copy = t.insights;
  const maps = labelMaps(copy);
  const riskPct = pct(data.ensemble_risk_score);
  const escalatePct = pct(data.escalate_noul);
  const rawSummary = data.tenant_analysis.executive_summary?.trim() ?? "";
  const summary = rawSummary && !isMachineSummary(rawSummary) ? rawSummary : null;
  const actionLinks = bottleneckDeepLinks(data.primary_bottleneck);
  const bottleneck = bottleneckLabel(data.primary_bottleneck, maps);
  const disposition = dispositionLabel(data.recommended_disposition, maps);

  return (
    <section
      aria-label={copy.aiDeepAnalysisTitle}
      className="vp-print-hide vp-deep-analysis-panel"
      data-consensus={data.consensus_status}
      data-bi-coupled={biCoupled ? "true" : undefined}
    >
      <header className="vp-deep-panel__header">
        <div className="vp-deep-panel__title-row">
          <h2 className="vp-deep-panel__title">{copy.aiDeepAnalysisTitle}</h2>
          <span className="vp-deep-badge" data-tone={data.consensus_status}>
            {consensusText(data.consensus_status, copy)}
          </span>
          <span className="vp-deep-chip">
            {data.degraded ? copy.aiFallbackBadge : data.source}
          </span>
          {data.cached && !data.degraded ? (
            <span className="vp-deep-chip">{copy.aiCachedBadge}</span>
          ) : null}
          <span className="vp-deep-meta">{data.latency_ms} ms</span>
        </div>
        <button type="button" onClick={onDismiss} className="vp-deep-dismiss">
          {copy.aiDismiss}
        </button>
      </header>

      {biCoupled ? (
        <p className="vp-deep-bi-coupled" role="status">
          {copy.aiBiDashboardCoupled}{" "}
          <Link href="/insights" className="vp-deep-bi-coupled__link">
            {copy.aiBiDashboardOverviewLink}
          </Link>
        </p>
      ) : null}

      <div className="vp-deep-kpi-grid">
        <div className="vp-deep-kpi" data-role="bottleneck">
          <p className="vp-deep-kpi__label">{copy.aiBottleneck}</p>
          <p className="vp-deep-kpi__value">{bottleneck}</p>
        </div>
        <div className="vp-deep-kpi" data-role="action">
          <p className="vp-deep-kpi__label">{copy.aiRecommendedAction}</p>
          <p className="vp-deep-kpi__value">{disposition}</p>
        </div>
        <div className="vp-deep-kpi" data-role="risk">
          <p className="vp-deep-kpi__label">{copy.aiRiskScore}</p>
          <p className="vp-deep-kpi__value tabular-nums">{riskPct}%</p>
          <p className="vp-deep-kpi__sub">
            {copy.aiEscalationScore} {escalatePct}%
          </p>
          <div
            className="vp-deep-risk-track"
            role="img"
            aria-label={`${copy.aiRiskScore} ${riskPct}%`}
          >
            <span className="vp-deep-risk-fill" style={{ width: `${riskPct}%` }} />
          </div>
        </div>
      </div>

      {actionLinks.length > 0 ? (
        <div className="vp-deep-next">
          <span className="vp-deep-next__label">{copy.aiNextSteps}</span>
          <div className="vp-deep-links">
            {actionLinks.map((link) => (
              <Link key={link.href} href={link.href} className="vp-deep-link">
                {deepLinkLabel(link.label_key, copy)}
              </Link>
            ))}
          </div>
        </div>
      ) : null}

      {summary ? <p className="vp-deep-summary">{summary}</p> : null}

      {data.alerts.length > 0 ? (
        <div className="vp-deep-section">
          <h3 className="vp-deep-section__title">{copy.aiAlertsHeading}</h3>
          <div className="vp-deep-alerts">
            {data.alerts.map((alert) => {
              const exposure = fmtMoneyList(alert.exposure_money);
              return (
                <article
                  key={alert.alert_id}
                  className="vp-deep-alert"
                  data-severity={alert.severity}
                >
                  <div className="vp-deep-alert__head">
                    <p className="vp-deep-alert__title">{alert.title}</p>
                    <span className="vp-deep-badge vp-deep-badge--sm" data-severity={alert.severity}>
                      {severityLabel(alert.severity, copy)}
                    </span>
                  </div>
                  <p className="vp-deep-alert__body">{alert.explanation}</p>
                  <p className="vp-deep-alert__action">{alert.recommended_action}</p>
                  {exposure ? <p className="vp-deep-money">{exposure}</p> : null}
                  {alert.deep_links.length > 0 ? (
                    <div className="vp-deep-links">
                      {alert.deep_links.map((link) => (
                        <Link
                          key={`${alert.alert_id}:${link.href}`}
                          href={link.href}
                          className="vp-deep-link"
                        >
                          {deepLinkLabel(link.label_key, copy)}
                        </Link>
                      ))}
                    </div>
                  ) : null}
                </article>
              );
            })}
          </div>
        </div>
      ) : null}

      {data.insights.length > 0 ? (
        <div className="vp-deep-section">
          <h3 className="vp-deep-section__title">{copy.aiInsightsHeading}</h3>
          <div className="vp-deep-insights">
            {data.insights.map((ins) => {
              const impact = fmtMoneyList(ins.impact_money);
              return (
                <article
                  key={ins.insight_id}
                  className="vp-deep-insight"
                  data-sentiment={ins.sentiment === "no signal" ? "no-signal" : ins.sentiment}
                >
                  <div className="vp-deep-insight__head">
                    <p className="vp-deep-insight__headline">{ins.headline}</p>
                    <span className="vp-deep-chip vp-deep-chip--tone">
                      {sentimentLabel(ins.sentiment, copy)}
                    </span>
                  </div>
                  <p className="vp-deep-insight__body">{ins.narrative}</p>
                  {impact ? <p className="vp-deep-money">{impact}</p> : null}
                </article>
              );
            })}
          </div>
        </div>
      ) : null}

      <div className="vp-deep-section">
        <h3 className="vp-deep-section__title">{copy.aiAspectsHeading}</h3>
        <AspectMatrix slice={data.tenant_analysis} copy={copy} />
      </div>

      {data.site_analyses.length > 0 ? (
        <div className="vp-deep-section">
          <h3 className="vp-deep-section__title">{copy.aiDistressedSites}</h3>
          <div className="vp-deep-sites">
            {data.site_analyses.map((site) => {
              const siteSummary =
                site.executive_summary && !isMachineSummary(site.executive_summary)
                  ? site.executive_summary
                  : null;
              return (
                <article
                  key={site.site_id ?? site.site_code ?? site.site_name}
                  className="vp-deep-site"
                  data-health={site.health_status}
                >
                  <div className="vp-deep-site__head">
                    <div className="vp-deep-site__id">
                      <span className="vp-deep-site__code">{site.site_code}</span>
                      {site.site_name ? (
                        <span className="vp-deep-site__name">{site.site_name}</span>
                      ) : null}
                    </div>
                    <span className="vp-deep-badge vp-deep-badge--sm" data-health={site.health_status}>
                      {healthLabel(site.health_status, copy)}
                    </span>
                  </div>
                  {siteSummary ? <p className="vp-deep-site__summary">{siteSummary}</p> : null}
                  <AspectMatrix slice={site} copy={copy} overallOnly />
                </article>
              );
            })}
          </div>
        </div>
      ) : null}
    </section>
  );
}
