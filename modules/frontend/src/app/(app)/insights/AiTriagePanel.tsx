"use client";

import Link from "next/link";

import { useMessages } from "@/i18n/LocaleProvider";

import { bottleneckLabel, dispositionLabel, aspectLabel } from "./aiTriageLabels";

export type AiTriageAspectScore = {
  aspect: string;
  score: string;
  label: string;
};

export type AiTriageDeepLink = {
  href: string;
  label_key: "primary" | "secondary" | "replenishment" | "admin";
};

export type AiTriagePayload = {
  source: string;
  degraded: boolean;
  degraded_reason?: string | null;
  overall_health: "critical" | "watch" | "healthy";
  primary_bottleneck: string;
  bottleneck_confidence: string;
  recommended_disposition: string;
  escalate_noul: string;
  aspects: AiTriageAspectScore[];
  deep_links: AiTriageDeepLink[];
  cached: boolean;
  latency_ms: number;
};

function healthBadgeClass(health: AiTriagePayload["overall_health"]): string {
  if (health === "critical") return "border-danger/40 bg-danger/10 text-danger";
  if (health === "watch") return "border-amber-500/40 bg-amber-500/10 text-amber-800 dark:text-amber-200";
  return "border-teal/40 bg-teal-soft text-teal-deep";
}

function linkLabel(
  key: AiTriageDeepLink["label_key"],
  copy: ReturnType<typeof useMessages>["insights"],
): string {
  if (key === "replenishment") return copy.aiLinkReplenishment;
  if (key === "admin") return copy.aiLinkAdmin;
  if (key === "secondary") return copy.aiLinkSecondary;
  return copy.aiLinkPrimary;
}

export function AiTriagePanel({
  data,
  onDismiss,
}: {
  data: AiTriagePayload;
  onDismiss: () => void;
}) {
  const t = useMessages();
  const copy = t.insights;
  const maps = {
    aiBottlenecks: copy.aiBottlenecks,
    aiDispositions: copy.aiDispositions,
    aiAspects: copy.aiAspects,
  };

  return (
    <section
      aria-label={copy.aiTriageTitle}
      className="vp-print-hide border border-line bg-surface-subtle/60 p-4 space-y-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-semibold text-ink">{copy.aiTriageTitle}</h2>
          <span className={`inline-flex items-center border px-2 py-0.5 text-xs font-semibold uppercase ${healthBadgeClass(data.overall_health)}`}>
            {data.overall_health}
          </span>
          <span className="inline-flex items-center border border-line px-2 py-0.5 text-xs text-ink-muted">
            {data.degraded ? copy.aiFallbackBadge : copy.aiModelBadge}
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

      <div className="grid gap-3 sm:grid-cols-3 text-sm">
        <div className="border border-line/70 bg-surface p-3 space-y-1">
          <p className="text-xs uppercase tracking-wide text-ink-muted">{copy.aiBottleneck}</p>
          <p className="font-semibold text-ink">
            {bottleneckLabel(data.primary_bottleneck, maps)}{" "}
            <span className="text-xs font-normal text-ink-muted">
              ({Math.round(Number(data.bottleneck_confidence) * 100)}%)
            </span>
          </p>
        </div>
        <div className="border border-line/70 bg-surface p-3 space-y-1">
          <p className="text-xs uppercase tracking-wide text-ink-muted">{copy.aiRecommendedAction}</p>
          <p className="font-medium text-ink">{dispositionLabel(data.recommended_disposition, maps)}</p>
        </div>
        <div className="border border-line/70 bg-surface p-3 space-y-1">
          <p className="text-xs uppercase tracking-wide text-ink-muted">{copy.aiEscalationScore}</p>
          <p className="font-semibold text-ink">{Math.round(Number(data.escalate_noul) * 100)}%</p>
        </div>
      </div>

      {data.aspects.length > 0 ? (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
          {data.aspects.map((item) => {
            const pct = Math.max(0, Math.min(100, Math.round(Number(item.score) * 100)));
            return (
              <div key={item.aspect} className="border border-line/60 bg-surface p-2.5 space-y-1.5">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-ink truncate">{aspectLabel(item.aspect, maps)}</span>
                  <span className="tabular-nums text-ink-muted">{pct}%</span>
                </div>
                <div className="h-1.5 w-full bg-line/50 overflow-hidden">
                  <div className="h-full bg-teal" style={{ width: `${pct}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      ) : null}

      {data.deep_links.length > 0 ? (
        <div className="flex flex-wrap gap-2 pt-1">
          {data.deep_links.map((link) => (
            <Link
              key={`${link.href}:${link.label_key}`}
              href={link.href}
              className="border border-teal/50 bg-teal-soft/50 px-2.5 py-1 text-xs font-medium text-teal-deep hover:bg-teal-soft"
            >
              {linkLabel(link.label_key, copy)} → {link.href}
            </Link>
          ))}
        </div>
      ) : null}
    </section>
  );
}
