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
