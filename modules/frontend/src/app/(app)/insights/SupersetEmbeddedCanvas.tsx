"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { useLocale, useMessages } from "@/i18n/LocaleProvider";
import { apiFetch } from "@/lib/api";
import { filterPayloadFromSearchParams } from "@/lib/insightsFilters";
import {
  buildSupersetEmbeddedUrl,
  sanitizeSupersetActionHref,
  type SupersetDashboardKind,
  type SupersetEmbedTokenResponse,
} from "@/lib/supersetEmbed";

type Props = {
  dashboardKind: SupersetDashboardKind;
  refreshSeq?: number;
  fallback: ReactNode;
};

/**
 * Option B Embedded Apache Superset Canvas (/bi/embedded/{uuid}).
 *
 * - Calls `POST /v1/insights/embed-token` to mint a short-lived Guest JWT with tenant + site RLS clauses.
 * - Auto-refreshes the Guest JWT before expiration (default 240s for a 300s token).
 * - Bridges `postMessage({ type: "vp:navigate", href })` and `target="_top"` links to the parent Next.js router.
 * - Gracefully falls back to `fallback` (native React view) when `SUPERSET_EMBED_ENABLED=false`.
 */
export function SupersetEmbeddedCanvas({ dashboardKind, refreshSeq = 0, fallback }: Props) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { locale } = useLocale();
  const copy = useMessages().insights;
  const [embedState, setEmbedState] = useState<SupersetEmbedTokenResponse | null>(null);
  const [checked, setChecked] = useState(false);
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const queryStr = searchParams.toString();

  const fetchToken = useCallback(async () => {
    const filterPayload = filterPayloadFromSearchParams(new URLSearchParams(queryStr));
    const response = await apiFetch<SupersetEmbedTokenResponse>("insights/embed-token", {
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
    return response;
  }, [dashboardKind, queryStr]);

  useEffect(() => {
    let active = true;
    let refreshTimer: number | undefined;

    fetchToken()
      .then((res) => {
        if (!active) return;
        setEmbedState(res);
        setChecked(true);
        if (res.enabled && res.guest_token) {
          const refreshMs = Math.max(45_000, (res.expires_in_seconds - 60) * 1000);
          refreshTimer = window.setInterval(() => {
            void fetchToken()
              .then((next) => {
                if (!active) return;
                setEmbedState(next);
                if (next.guest_token && iframeRef.current?.contentWindow) {
                  iframeRef.current.contentWindow.postMessage(
                    { type: "superset:guest_token", guestToken: next.guest_token },
                    window.location.origin,
                  );
                }
              })
              .catch(() => {
                /* keep existing session active */
              });
          }, refreshMs);
        }
      })
      .catch(() => {
        if (!active) return;
        setEmbedState(null);
        setChecked(true);
      });

    return () => {
      active = false;
      if (refreshTimer !== undefined) window.clearInterval(refreshTimer);
    };
  }, [fetchToken, refreshSeq]);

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

  if (!checked) {
    return (
      <p className="text-sm text-ink-muted" role="status" data-report-pending="true">
        {copy.loading}
      </p>
    );
  }

  if (!embedState || !embedState.enabled || !embedState.guest_token) {
    return <>{fallback}</>;
  }

  const iframeSrc = buildSupersetEmbeddedUrl({
    supersetPublicUrl: embedState.superset_public_url,
    dashboardId: embedState.dashboard_id,
    searchParams: new URLSearchParams(queryStr),
    locale,
    costVisible: embedState.cost_visible,
    refreshSeq,
  });

  return (
    <section
      className="space-y-2"
      aria-label={`Apache Superset · ${dashboardKind}`}
      data-testid="superset-embedded-canvas"
    >
      <iframe
        ref={iframeRef}
        src={iframeSrc}
        title={`VetPharma Track BI · ${dashboardKind}`}
        className="w-full min-h-[48rem] border border-line bg-surface rounded-sm"
        sandbox="allow-same-origin allow-scripts allow-forms allow-popups allow-downloads allow-top-navigation-by-user-activation"
        onLoad={() => {
          if (embedState.guest_token && iframeRef.current?.contentWindow) {
            iframeRef.current.contentWindow.postMessage(
              { type: "superset:guest_token", guestToken: embedState.guest_token },
              window.location.origin,
            );
          }
        }}
      />
    </section>
  );
}
