/** Insights filter keys that live in the URL (bookmarkable / shareable). */

export const INSIGHTS_FILTER_KEYS = [
  "site_id",
  "barn_id",
  "stage_id",
  "item_class",
  "item_id",
  "supplier_id",
  "group_by",
  "from",
  "to",
  "bucket",
  "currency",
] as const;

/** Session-only cover scenario (never stored unless Save as default). */
export const INSIGHTS_SCENARIO_KEYS = ["cover_min_days", "cover_max_days", "cover_basis"] as const;

export const INSIGHTS_BUCKETS = ["day", "week", "month", "quarter", "year"] as const;

export type InsightsFilterKey = (typeof INSIGHTS_FILTER_KEYS)[number];

/** Read present filter values once; omit empty keys. */
export function filtersFromSearchParams(
  params: URLSearchParams,
  keys: readonly InsightsFilterKey[] = INSIGHTS_FILTER_KEYS,
): Partial<Record<InsightsFilterKey, string>> {
  const out: Partial<Record<InsightsFilterKey, string>> = {};
  for (const key of keys) {
    const value = params.get(key)?.trim();
    if (value) out[key] = value;
  }
  return out;
}

/** Build query string params from a filter map (empty values dropped). */
export function searchParamsFromFilters(
  filters: Partial<Record<InsightsFilterKey, string>>,
  keys: readonly InsightsFilterKey[] = INSIGHTS_FILTER_KEYS,
): URLSearchParams {
  const next = new URLSearchParams();
  for (const key of keys) {
    const value = filters[key]?.trim();
    if (value) next.set(key, value);
  }
  return next;
}

/** Round-trip helper for tests and Apply/Clear on the filter bar. */
export function roundTripFilters(
  params: URLSearchParams,
  keys: readonly InsightsFilterKey[] = INSIGHTS_FILTER_KEYS,
): URLSearchParams {
  return searchParamsFromFilters(filtersFromSearchParams(params, keys), keys);
}

const MULTI_UUID_KEYS = [
  "site_id",
  "barn_id",
  "item_id",
  "item_class",
  "reference_product_id",
  "supplier_id",
  "stage_id",
] as const;

/** Build JSON request payload matching backend ``InsightsAiRequestBody`` from URL search params. */
export function filterPayloadFromSearchParams(
  params: URLSearchParams,
  options: { forceRefresh?: boolean } = {},
): Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  for (const key of MULTI_UUID_KEYS) {
    const values = params
      .getAll(key)
      .map((v) => v.trim())
      .filter(Boolean);
    if (values.length > 0) payload[key] = values;
  }
  const currency = params.get("currency")?.trim();
  if (currency) payload.currency = currency;
  const from = params.get("from")?.trim();
  if (from) payload.from = from;
  const to = params.get("to")?.trim();
  if (to) payload.to = to;
  const bucket = params.get("bucket")?.trim();
  if (bucket) payload.bucket = bucket;
  const minDays = Number(params.get("cover_min_days"));
  if (params.get("cover_min_days")?.trim() && Number.isFinite(minDays)) {
    payload.cover_min_days = Math.trunc(minDays);
  }
  const maxDays = Number(params.get("cover_max_days"));
  if (params.get("cover_max_days")?.trim() && Number.isFinite(maxDays)) {
    payload.cover_max_days = Math.trunc(maxDays);
  }
  const basis = params.get("cover_basis")?.trim();
  if (basis) payload.cover_basis = basis;
  if (options.forceRefresh) payload.force_refresh = true;
  return payload;
}

/** Horizon fields deep analysis can push into the Insights URL (shared with Superset embed). */
export type DeepAnalysisHorizon = {
  site_id?: string[];
  barn_id?: string[];
  stage_id?: string[];
  from?: string;
  to?: string;
  bucket?: string;
  cover_min_days?: number;
  cover_max_days?: number;
  cover_basis?: string;
};

/**
 * Merge a deep-analysis horizon into the current Insights URL so native filters,
 * Guest JWT RLS, and BI charts share the same scope after a run.
 */
export function mergeDeepAnalysisHorizonIntoSearchParams(
  current: URLSearchParams,
  horizon: DeepAnalysisHorizon,
): URLSearchParams {
  const next = new URLSearchParams(current.toString());
  const multi: Array<keyof DeepAnalysisHorizon> = ["site_id", "barn_id", "stage_id"];
  for (const key of multi) {
    next.delete(key);
    const values = horizon[key];
    if (Array.isArray(values)) {
      for (const v of values) {
        const trimmed = String(v).trim();
        if (trimmed) next.append(key, trimmed);
      }
    }
  }
  for (const key of ["from", "to", "bucket", "cover_basis"] as const) {
    const raw = horizon[key];
    if (typeof raw === "string" && raw.trim()) next.set(key, raw.trim());
    else if (raw === undefined) {
      /* leave existing */
    } else next.delete(key);
  }
  for (const key of ["cover_min_days", "cover_max_days"] as const) {
    const n = horizon[key];
    if (typeof n === "number" && Number.isFinite(n)) next.set(key, String(Math.trunc(n)));
  }
  return next;
}
