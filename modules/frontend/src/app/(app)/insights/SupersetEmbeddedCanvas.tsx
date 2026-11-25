"use client";

import { embedDashboard } from "@superset-ui/embedded-sdk";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";
import { filterPayloadFromSearchParams } from "@/lib/insightsFilters";
import {
  buildSupersetUrlParams,
  resolveSupersetDomain,
  sanitizeSupersetActionHref,
  type SupersetDashboardKind,
  type SupersetEmbedTokenResponse,
} from "@/lib/supersetEmbed";

type Props = {
  dashboardKind: SupersetDashboardKind;
  refreshSeq?: number;
  fallback: ReactNode;
};

type EmbedPhase = "loading" | "ready" | "fallback";

/** Session sticky: avoid report-area loading flash when BI is soft-off or VM unreachable. */
type EmbedCapability = "unknown" | "off" | "on" | "degraded";
let embedCapability: EmbedCapability = "unknown";

/**
 * Option B Embedded Apache Superset Canvas via `@superset-ui/embedded-sdk`.
 *
 * - Calls `POST /v1/insights/embed-token` to mint a short-lived Guest JWT with tenant + site RLS clauses.
 * - SDK refreshes the Guest JWT through `fetchGuestToken` before expiry.
 * - Bridges `postMessage({ type: "vp:navigate", href })` to the parent Next.js router.
 * - Falls back to `fallback` (native React report) when embed is disabled or minting fails.
 * - Sticky session fallback when embed is off/degraded so AI deep analysis and native reports
 *   stay snappy while Superset VM 235 is missing.
 */
export function SupersetEmbeddedCanvas({ dashboardKind, refreshSeq = 0, fallback }: Props) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { locale } = useLocale();
  const copy = useMessages().insights;
  const initialPhase: EmbedPhase =
    embedCapability === "off" || embedCapability === "degraded" ? "fallback" : "loading";
  const [phase, setPhase] = useState<EmbedPhase>(initialPhase);
  const [bootstrap, setBootstrap] = useState<SupersetEmbedTokenResponse | null>(null);
  const mountRef = useRef<HTMLDivElement | null>(null);
  const queryStr = searchParams.toString();

  const fetchToken = useCallback(async (): Promise<SupersetEmbedTokenResponse> => {
    const filterPayload = filterPayloadFromSearchParams(new URLSearchParams(queryStr));
    return apiFetch<SupersetEmbedTokenResponse>("insights/embed-token", {
      method: "POST",
      body: {
        dashboard_kind: dashboardKind,
        site_id: filterPayload.site_id ?? [],
        barn_id: filterPayload.barn_id ?? [],
        item_id: filterPayload.item_id ?? [],
        item_class: filterPayload.item_class ?? [],
        reference_product_id: filterPayload.reference_product_id ?? [],
        supplier_id: filterPayload.supplier_id ?? [],
        stage_id: filterPayload.stage_id ?? [],
        currency: filterPayload.currency ?? null,
      },
    });
  }, [dashboardKind, queryStr]);

  useEffect(() => {
    function onMessage(event: MessageEvent) {
      if (event.origin !== window.location.origin) return;
      const data = event.data as { type?: string; href?: unknown } | null;
      if (!data || data.type !== "vp:navigate") return;
      const safeHref = sanitizeSupersetActionHref(data.href);
      if (safeHref) {
        router.push(safeHref);
      }
    }
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [router]);

  useEffect(() => {
    // Soft-off from API: stay on native for the session (no loading flash).
    if (embedCapability === "off") {
      setPhase("fallback");
      setBootstrap(null);
      return;
    }
    // Degraded (VM/SDK failure): show native immediately, re-probe in background
    // when filters/refreshSeq change so bring-up of VM 235 can recover without reload.
    const skipLoadingFlash = embedCapability === "degraded";
    let cancelled = false;
    if (!skipLoadingFlash) setPhase("loading");
    setBootstrap(null);

    fetchToken()
      .then((res) => {
        if (cancelled) return;
        if (!res.enabled || !res.guest_token || !res.dashboard_id) {
          embedCapability = "off";
          setPhase("fallback");
          return;
        }
        embedCapability = "on";
        setBootstrap(res);
        setPhase("ready");
      })
      .catch(() => {
        if (!cancelled) {
          embedCapability = "degraded";
          setPhase("fallback");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [fetchToken, refreshSeq]);

  useEffect(() => {
    if (phase !== "ready" || !bootstrap) return;
    const mountPoint = mountRef.current;
    if (!mountPoint) return;

    let cancelled = false;
    let unmount: (() => void) | undefined;
    mountPoint.replaceChildren();

    const urlParams = buildSupersetUrlParams({
      searchParams: new URLSearchParams(queryStr),
      locale,
      costVisible: bootstrap.cost_visible,
      refreshSeq,
    });

    void embedDashboard({
      id: bootstrap.dashboard_id,
      supersetDomain: resolveSupersetDomain(bootstrap.superset_public_url),
      mountPoint,
      fetchGuestToken: async () => {
        const next = await fetchToken();
        if (!next.enabled || !next.guest_token) {
          throw new Error("superset_embed_disabled");
        }
        return next.guest_token;
      },
      dashboardUiConfig: {
        hideTitle: true,
        hideTab: true,
        hideChartControls: false,
        filters: {
          visible: false,
          expanded: false,
        },
        urlParams,
      },
    })
      .then((embedded) => {
        if (cancelled) {
          embedded.unmount();
          return;
        }
        unmount = () => embedded.unmount();
      })
      .catch(() => {
        if (!cancelled) {
          embedCapability = "degraded";
          setPhase("fallback");
        }
      });

    return () => {
      cancelled = true;
      unmount?.();
    };
  }, [phase, bootstrap, fetchToken, locale, queryStr, refreshSeq]);

  if (phase === "loading") {
    return (
      <p className="text-sm text-ink-muted" role="status" data-report-pending="true">
        {copy.loading}
      </p>
    );
  }

  if (phase === "fallback") {
    return <>{fallback}</>;
  }

  return (
    <section
      className="space-y-2"
      aria-label={`Apache Superset · ${dashboardKind}`}
      data-testid="superset-embedded-canvas"
    >
      <div
        ref={mountRef}
        className="w-full min-h-[48rem] border border-line bg-surface rounded-sm overflow-hidden [&_iframe]:w-full [&_iframe]:min-h-[48rem] [&_iframe]:border-0"
      />
    </section>
  );
}
