"use client";

import { createQueryKeys } from "@papita/web-core";
import { idempotentMutation } from "@papita/web-data";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { ErrorPanel } from "@/components/ErrorPanel";
import { useSelectedBin } from "@/components/AppProviders";
import { useMessages } from "@/i18n/LocaleProvider";
import { hasPermission } from "@/lib/acl";
import { apiFetch, formatApiError } from "@/lib/api";
import { dashboardTabEnabled } from "@/lib/dashboardTabs";
import { mergeDeepAnalysisHorizonIntoSearchParams } from "@/lib/insightsFilters";
import { MODULE_ACCESS, moduleAccessDecision } from "@/lib/modules";
import type { ProductionStage } from "@/lib/productionStage";

import {
  DeepAnalysisForm,
  type DeepAnalysisConfig,
} from "../DeepAnalysisDialog";
import {
  DeepFinancialAnalysisPanel,
  type DeepFinancialAnalysisPayload,
} from "../DeepFinancialAnalysisPanel";

function deepAnalysisBody(config: DeepAnalysisConfig): Record<string, unknown> {
  const body: Record<string, unknown> = {};
  if (config.site_id?.length) body.site_id = config.site_id;
  if (config.barn_id?.length) body.barn_id = config.barn_id;
  if (config.stage_id?.length) body.stage_id = config.stage_id;
  if (config.from) body.from = config.from;
  if (config.to) body.to = config.to;
  if (config.bucket) body.bucket = config.bucket;
  if (config.cover_min_days !== undefined)
    body.cover_min_days = config.cover_min_days;
  if (config.cover_max_days !== undefined)
    body.cover_max_days = config.cover_max_days;
  if (config.cover_basis) body.cover_basis = config.cover_basis;
  if (config.force_refresh) body.force_refresh = true;
  return body;
}

export function DeepAnalysisPage() {
  const t = useMessages();
  const copy = t.insights;
  const router = useRouter();
  const searchParams = useSearchParams();
  const { sites, auth, settings } = useSelectedBin();
  const canAnalyse =
    moduleAccessDecision(MODULE_ACCESS.insights, auth, settings) === "allowed";
  const canSeeCost = hasPermission(auth, "insights.cost.view");
  const tabOn = dashboardTabEnabled("/insights/deep-analysis", settings);
  const allowed = canAnalyse && canSeeCost && tabOn;

  const queryKeys = useMemo(
    () => createQueryKeys({ tenantId: auth.tenant_id, principalId: auth.user_id }),
    [auth.tenant_id, auth.user_id],
  );
  const stagesQuery = useQuery({
    queryKey: useMemo(() => queryKeys.resource("production-stages").list(), [queryKeys]),
    enabled: allowed,
    queryFn: async () => {
      try {
        const body = await apiFetch<{ items: ProductionStage[] }>("production-stages");
        return body.items ?? [];
      } catch {
        return [] as ProductionStage[];
      }
    },
  });
  const stages = stagesQuery.data ?? [];
  const [result, setResult] = useState<DeepFinancialAnalysisPayload | null>(
    null,
  );
  const [error, setError] = useState<{ title: string; guidance: string } | null>(
    null,
  );
  const [snapshotSaved, setSnapshotSaved] = useState(false);
  const reqSeq = useRef(0);
  const suppressResetRef = useRef(false);
  const query = searchParams.toString();

  const analysisMutation = useMutation({
    mutationFn: idempotentMutation<
      { config: DeepAnalysisConfig; seq: number },
      DeepFinancialAnalysisPayload
    >(({ config }, idempotencyKey) =>
      apiFetch<DeepFinancialAnalysisPayload>("insights/ai-analysis", {
        method: "POST",
        idempotencyKey,
        body: deepAnalysisBody(config),
        signal: AbortSignal.timeout(55_000),
      }),
    ),
    onSuccess: (res, { config, seq }) => {
      if (reqSeq.current !== seq) return;
      setResult(res);
      setSnapshotSaved(true);
      const next = mergeDeepAnalysisHorizonIntoSearchParams(
        new URLSearchParams(searchParams.toString()),
        config,
      );
      const nextQuery = next.toString();
      if (nextQuery !== searchParams.toString()) {
        suppressResetRef.current = true;
        router.replace(
          nextQuery
            ? `/insights/deep-analysis?${nextQuery}`
            : "/insights/deep-analysis",
        );
      }
    },
    onError: (err, { seq }) => {
      if (reqSeq.current !== seq) return;
      const formatted = formatApiError(err);
      setError({
        title: formatted.title || copy.deepAnalysis,
        guidance: formatted.guidance || copy.aiUnavailableError,
      });
      setSnapshotSaved(false);
    },
  });
  const loading = analysisMutation.isPending;

  useEffect(() => {
    if (suppressResetRef.current) {
      suppressResetRef.current = false;
      return;
    }
    reqSeq.current += 1;
    setResult(null);
    setSnapshotSaved(false);
    setError(null);
  }, [query]);

  const initial = useMemo(
    () => ({
      siteId: searchParams.get("site_id") ?? "",
      barnId: searchParams.get("barn_id") ?? "",
      stageId: searchParams.get("stage_id") ?? "",
      from: searchParams.get("from") ?? "",
      to: searchParams.get("to") ?? "",
      coverMin: searchParams.get("cover_min_days") ?? "",
      coverMax: searchParams.get("cover_max_days") ?? "",
      coverBasis: searchParams.get("cover_basis") ?? "",
    }),
    [searchParams],
  );

  if (!allowed) {
    return (
      <p
        className="text-sm text-ink-muted leading-relaxed text-pretty"
        role="status"
      >
        {copy.deepAnalysisUnavailable}
      </p>
    );
  }

  return (
    <div className="space-y-5">
      <h2 className="text-lg font-semibold text-ink">{copy.deepAnalysis}</h2>

      <DeepAnalysisForm
        key={query}
        loading={loading}
        sites={sites}
        stages={stages}
        settings={settings}
        initial={initial}
        onRun={(config) => {
          const seq = ++reqSeq.current;
          setError(null);
          setSnapshotSaved(false);
          analysisMutation.mutate({ config, seq });
        }}
      />

      {error ? (
        <div className="vp-print-hide">
          <ErrorPanel
            title={error.title}
            guidance={error.guidance}
            onDismiss={() => setError(null)}
            dismissLabel={copy.aiDismiss}
          />
        </div>
      ) : null}

      {result ? (
        <DeepFinancialAnalysisPanel
          data={result}
          snapshotSaved={snapshotSaved}
          onDismiss={() => {
            setResult(null);
            setSnapshotSaved(false);
          }}
        />
      ) : null}
    </div>
  );
}
