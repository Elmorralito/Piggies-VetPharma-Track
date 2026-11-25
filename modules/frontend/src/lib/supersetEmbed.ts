/**
 * Pure helpers for Apache Superset embedded dashboard integration (Option B).
 * Kept free of `@/` runtime imports so `node --test` can execute unit tests directly.
 */

export type SupersetDashboardKind =
  | "panel"
  | "overview"
  | "purchasing"
  | "monthly"
  | "stock"
  | "waste"
  | "expiry"
  | "balance";

export type SupersetEmbedTokenResponse = {
  enabled: boolean;
  superset_public_url: string;
  dashboard_kind: SupersetDashboardKind;
  dashboard_id: string;
  guest_token?: string | null;
  expires_in_seconds: number;
  cost_visible: boolean;
  rls_clauses: string[];
};

const ROUTE_TO_KIND: ReadonlyArray<readonly [string, SupersetDashboardKind]> = [
  ["/insights/purchasing", "purchasing"],
  ["/insights/monthly", "monthly"],
  ["/insights/stock", "stock"],
  ["/insights/waste", "waste"],
  ["/insights/expiry", "expiry"],
  ["/insights/balance", "balance"],
  // `/insights` → overview. `panel` exists in the catalog for a future home/triage surface, not routed yet.
  ["/insights", "overview"],
];

/** Resolve which Superset dashboard corresponds to the current Next.js pathname. */
export function resolveSupersetDashboardKind(pathname: string): SupersetDashboardKind | null {
  for (const [prefix, kind] of ROUTE_TO_KIND) {
    if (pathname === prefix || pathname.startsWith(`${prefix}/`)) {
      return kind;
    }
  }
  return null;
}

const FORWARDED_URL_KEYS = [
  "site_id",
  "barn_id",
  "stage_id",
  "item_class",
  "item_id",
  "supplier_id",
  "reference_product_id",
  "group_by",
  "from",
  "to",
  "bucket",
  "currency",
  "cover_min_days",
  "cover_max_days",
  "cover_basis",
  "period",
  "alerts",
] as const;

/**
 * Absolute Superset origin+root for `@superset-ui/embedded-sdk`.
 * Relative `/bi` (Helm default) resolves against the page origin so Envoy can proxy same-site.
 */
export function resolveSupersetDomain(
  publicUrl: string,
  pageOrigin: string = typeof window !== "undefined" ? window.location.origin : "",
): string {
  const trimmed = publicUrl.trim().replace(/\/+$/, "") || "/bi";
  if (/^https?:\/\//i.test(trimmed)) {
    return trimmed;
  }
  const path = trimmed.startsWith("/") ? trimmed : `/${trimmed}`;
  const origin = pageOrigin.replace(/\/+$/, "");
  return origin ? `${origin}${path}` : path;
}

/** URL params forwarded into the embedded dashboard (native filters / Jinja). */
export function buildSupersetUrlParams(options: {
  searchParams: URLSearchParams;
  locale: string;
  costVisible: boolean;
  refreshSeq?: number;
}): Record<string, string> {
  const params: Record<string, string> = {
    locale: options.locale === "es_LATAM" ? "es" : "en",
    cost_visible: options.costVisible ? "1" : "0",
  };
  for (const key of FORWARDED_URL_KEYS) {
    const val = options.searchParams.get(key)?.trim();
    if (val) params[key] = val;
  }
  if (options.refreshSeq && options.refreshSeq > 0) {
    params._r = String(options.refreshSeq);
  }
  return params;
}

/** @deprecated Prefer embedDashboard + resolveSupersetDomain; kept for unit coverage of filter forwarding. */
export function buildSupersetEmbeddedUrl(options: {
  supersetPublicUrl: string;
  dashboardId: string;
  searchParams: URLSearchParams;
  locale: string;
  costVisible: boolean;
  refreshSeq?: number;
}): string {
  const base = resolveSupersetDomain(options.supersetPublicUrl, "");
  const query = new URLSearchParams(
    buildSupersetUrlParams({
      searchParams: options.searchParams,
      locale: options.locale,
      costVisible: options.costVisible,
      refreshSeq: options.refreshSeq,
    }),
  );
  query.set("standalone", "3");
  query.set("show_filters", "0");
  query.set("expand_filters", "0");
  return `${base}/embedded/${encodeURIComponent(options.dashboardId)}/?${query.toString()}`;
}

/** Validate a postMessage navigation target from an embedded Superset action link (fail closed). */
export function sanitizeSupersetActionHref(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  const trimmed = raw.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.startsWith("/\\")) {
    return null;
  }
  if (trimmed.includes("://") || /[\u0000-\u001F\u007F]/.test(trimmed)) {
    return null;
  }
  const allowedPrefixes = [
    "/procurement",
    "/catalog",
    "/transfers",
    "/stock/consume",
    "/ledger",
    "/replenishment",
    "/counts",
    "/insights",
    "/admin/insights",
  ];
  if (!allowedPrefixes.some((prefix) => trimmed === prefix || trimmed.startsWith(`${prefix}?`) || trimmed.startsWith(`${prefix}/`))) {
    return null;
  }
  return trimmed;
}
