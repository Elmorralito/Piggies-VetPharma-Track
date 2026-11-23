/**
 * Panel alert triage: guidance keys (§8.2), deep links (§8.3), ordering (§8.1),
 * and post-login landing by role (strategy §7.4 / landing_route_by_role default).
 *
 * Kept free of `@/` imports so node:test can load it (same pattern as monthCuts).
 */

/** Type-only — erased for node:test; keep free of runtime `@/` imports. */
import type { AuthContext, TrackingRow, TrackingStatus } from "./types";

export type BandMetric = "ordered" | "received" | "consumed" | "consumption_purchase_ratio";

export type GuidanceKey =
  | `${BandMetric}.above`
  | `${BandMetric}.below`
  | "insufficient_history"
  | "insufficient_history.admin"
  | "period.current.note"
  | "excess"
  | "at_risk"
  | "stock_out"
  | "ppv"
  | "lead_time"
  | "waste_rate"
  | "expiring"
  | "bought_ahead";

export type AlertKind =
  | `ordered.${"above" | "below"}`
  | `received.${"above" | "below"}`
  | `consumed.${"above" | "below"}`
  | `consumption_purchase_ratio.${"above" | "below"}`
  | "excess"
  | "at_risk"
  | "stock_out"
  | "ppv"
  | "lead_time"
  | "waste_rate"
  | "expiring"
  | "bought_ahead"
  | "insufficient_history";

export type DeepLink = { href: string; labelKey: "primary" | "secondary" | "replenishment" | "admin" };

/** Default map until Admin (Phase 4) persists `landing_route_by_role`. */
export const DEFAULT_LANDING_ROUTE_BY_ROLE: Readonly<Record<string, string>> = {
  director: "/insights",
};

const INSIGHTS_ROLES = ["director", "inventory_manager", "approver"] as const;
const ROLE_TENANT_ADMIN = "tenant_admin";

function grantRoleCodes(auth: AuthContext): Set<string> {
  return new Set(auth.site_role_grants.map((g) => g.role_code));
}

function hasTenantAdmin(auth: AuthContext): boolean {
  return auth.site_role_grants.some((g) => g.role_code === ROLE_TENANT_ADMIN);
}

function hasPermission(auth: AuthContext, permission: string): boolean {
  if (hasTenantAdmin(auth)) return true;
  return (auth.site_permissions ?? []).some((row) => row.permissions.includes(permission));
}

/** Local copy of `@/lib/safe-path` so node:test can load this module without path aliases. */
function safePostLoginPath(raw: string | null | undefined, fallback = "/"): string {
  if (raw == null) return fallback;
  const value = raw.trim();
  if (!value.startsWith("/")) return fallback;
  if (value.startsWith("//") || value.startsWith("/\\")) return fallback;
  if (value.includes("\\") || value.includes("://")) return fallback;
  if (/[\u0000-\u001F\u007F]/.test(value)) return fallback;
  try {
    const parsed = new URL(value, "http://vp.local");
    if (parsed.origin !== "http://vp.local") return fallback;
    if (parsed.username || parsed.password) return fallback;
    const safe = `${parsed.pathname}${parsed.search}${parsed.hash}`;
    const path = safe.startsWith("/") ? safe : fallback;
    const pathname = path.split(/[?#]/, 1)[0] ?? fallback;
    if (pathname === "/api" || pathname.startsWith("/api/")) return fallback;
    if (pathname.startsWith("/_next")) return fallback;
    if (pathname === "/login") return fallback;
    return path;
  } catch {
    return fallback;
  }
}

function canAccessInsights(auth: AuthContext): boolean {
  if (hasTenantAdmin(auth)) return true;
  const roles = grantRoleCodes(auth);
  if (INSIGHTS_ROLES.some((role) => roles.has(role))) return true;
  return hasPermission(auth, "insights.view");
}

export function resolveGuidanceKey(metric: BandMetric, status: TrackingStatus): GuidanceKey | null {
  if (status === "insufficient_history") return "insufficient_history";
  if (status === "above" || status === "below") return `${metric}.${status}`;
  return null;
}

/** First flagged metric on a balance row, preferring above then below (§8.1). */
export function primaryBandAlert(
  row: TrackingRow,
): { metric: BandMetric; status: "above" | "below"; key: GuidanceKey } | null {
  const order: BandMetric[] = ["ordered", "received", "consumed", "consumption_purchase_ratio"];
  for (const status of ["above", "below"] as const) {
    for (const metric of order) {
      if (row[metric]?.status === status) {
        return { metric, status, key: `${metric}.${status}` };
      }
    }
  }
  return null;
}

function relativeDistance(row: TrackingRow, metric: BandMetric): number {
  const m = row[metric];
  if (!m) return 0;
  const current = Number(m.current);
  if (!Number.isFinite(current)) return 0;
  if (m.status === "above" && m.upper != null) {
    const upper = Number(m.upper);
    return Number.isFinite(upper) && upper !== 0 ? (current - upper) / Math.abs(upper) : Math.abs(current);
  }
  if (m.status === "below" && m.lower != null) {
    const lower = Number(m.lower);
    return Number.isFinite(lower) && lower !== 0 ? (lower - current) / Math.abs(lower) : Math.abs(current);
  }
  return 0;
}

/** above before below, then relative distance outside the band, then site code, then item code. */
export function compareAlertRows(a: TrackingRow, b: TrackingRow): number {
  const aAlert = primaryBandAlert(a);
  const bAlert = primaryBandAlert(b);
  const aRank = aAlert?.status === "above" ? 0 : aAlert?.status === "below" ? 1 : 2;
  const bRank = bAlert?.status === "above" ? 0 : bAlert?.status === "below" ? 1 : 2;
  if (aRank !== bRank) return aRank - bRank;
  if (aAlert && bAlert) {
    const dist = relativeDistance(b, bAlert.metric) - relativeDistance(a, aAlert.metric);
    if (dist !== 0) return dist;
  }
  const site = a.site_code.localeCompare(b.site_code);
  if (site !== 0) return site;
  return a.item_code.localeCompare(b.item_code);
}

function qs(parts: Record<string, string | undefined | null>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(parts)) {
    if (value) params.set(key, value);
  }
  const out = params.toString();
  return out ? `?${out}` : "";
}

/** Deep links for a band alert row (§8.3). Caller gates with `insightLinkAllowed`. */
export function bandAlertDeepLinks(row: TrackingRow, replenishmentOn: boolean): DeepLink[] {
  const alert = primaryBandAlert(row);
  if (!alert) {
    return [{ href: `/insights/balance?item_id=${row.item_id}&site_id=${row.site_id}`, labelKey: "primary" }];
  }
  const place = { item_id: row.item_id, site_id: row.site_id };
  const links: DeepLink[] = [];
  const kind = `${alert.metric}.${alert.status}` as AlertKind;

  if (kind === "ordered.above" || kind === "ordered.below") {
    links.push({
      href: `/procurement${qs({ tab: "orders", ...place, status: "open" })}`,
      labelKey: "primary",
    });
    links.push({ href: `/catalog/items/${row.item_id}`, labelKey: "secondary" });
  } else if (kind === "received.below") {
    links.push({
      href: `/procurement${qs({
        tab: "orders",
        ...place,
        status: "CONFIRMED,PARTIALLY_RECEIVED",
      })}`,
      labelKey: "primary",
    });
    links.push({
      href: `/transfers${qs({ destination_site_id: row.site_id, item_id: row.item_id })}`,
      labelKey: "secondary",
    });
  } else if (kind === "received.above") {
    links.push({
      href: `/ledger${qs({
        item_id: row.item_id,
        item_code: row.item_code,
        site_id: row.site_id,
        movement_type: "receipt",
        from: row.period_start,
        to: row.period_end,
      })}`,
      labelKey: "primary",
    });
    links.push({
      href: `/procurement${qs({ tab: "orders", item_id: row.item_id })}`,
      labelKey: "secondary",
    });
  } else if (kind === "consumed.above" || kind === "consumed.below") {
    links.push({
      href: `/ledger${qs({
        item_id: row.item_id,
        item_code: row.item_code,
        site_id: row.site_id,
        movement_type: "consumption",
        from: row.period_start,
        to: row.period_end,
      })}`,
      labelKey: "primary",
    });
    links.push({ href: `/stock/consume${qs({ item_id: row.item_id })}`, labelKey: "secondary" });
  } else if (kind === "consumption_purchase_ratio.above" || kind === "consumption_purchase_ratio.below") {
    links.push({ href: "/feed-storage", labelKey: "primary" });
  }

  if (replenishmentOn) {
    links.push({ href: `/replenishment${qs({ item_id: row.item_id })}`, labelKey: "replenishment" });
  }

  links.push({
    href: `/insights/balance${qs({
      item_id: row.item_id,
      site_id: row.site_id,
      period: row.period_complete ? "previous" : "current",
    })}`,
    labelKey: "secondary",
  });

  return links;
}

/** Fourth Panel card: drafts when replenishment is on, else rows without a baseline. */
export function panelFourthCard(summary: {
  replenishment_drafts: number | null;
  insufficient_history: number;
}): { href: string; count: number; kind: "drafts" | "baseline" } {
  if (summary.replenishment_drafts != null) {
    return { href: "/replenishment", count: summary.replenishment_drafts, kind: "drafts" };
  }
  return {
    href: "/insights/balance?period=current",
    count: summary.insufficient_history,
    kind: "baseline",
  };
}

/**
 * After tenant selection: honor an explicit return path; otherwise apply
 * `landing_route_by_role` (default director → `/insights`), falling back to `/`.
 */
export function resolveLandingRoute(
  auth: AuthContext,
  options?: {
    map?: Readonly<Record<string, string>>;
    explicitNext?: string | null;
  },
): string {
  const explicit = safePostLoginPath(options?.explicitNext ?? null);
  if (explicit !== "/") return explicit;

  const map = options?.map ?? DEFAULT_LANDING_ROUTE_BY_ROLE;
  const roles = grantRoleCodes(auth);
  if (hasTenantAdmin(auth) && map.tenant_admin) {
    const path = safePostLoginPath(map.tenant_admin);
    if (path.startsWith("/insights") && !canAccessInsights(auth)) return "/";
    return path;
  }
  for (const [role, route] of Object.entries(map)) {
    if (!roles.has(role)) continue;
    const path = safePostLoginPath(route);
    if (path.startsWith("/insights") && !canAccessInsights(auth)) return "/";
    return path;
  }
  return "/";
}
