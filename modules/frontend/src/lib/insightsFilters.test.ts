import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  filterPayloadFromSearchParams,
  filtersFromSearchParams,
  mergeDeepAnalysisHorizonIntoSearchParams,
  roundTripFilters,
  searchParamsFromFilters,
} from "./insightsFilters.ts";

describe("insights filter URL round trip", () => {
  it("keeps only known non-empty filter keys", () => {
    const params = new URLSearchParams(
      "site_id=s1&currency=USD&junk=1&group_by=barn&item_id=&supplier_id=sup",
    );
    const filters = filtersFromSearchParams(params);
    assert.deepEqual(filters, {
      site_id: "s1",
      currency: "USD",
      group_by: "barn",
      supplier_id: "sup",
    });
  });

  it("round-trips filters without inventing keys", () => {
    const original = new URLSearchParams("site_id=s1&from=2026-01-01&to=2026-01-31&currency=cop");
    const again = roundTripFilters(original);
    assert.equal(again.toString(), "site_id=s1&from=2026-01-01&to=2026-01-31&currency=cop");
    assert.equal(searchParamsFromFilters({ site_id: "s1", currency: "" }).toString(), "site_id=s1");
  });

  it("builds JSON AI request body from search params", () => {
    const params = new URLSearchParams(
      "site_id=s1&site_id=s2&from=2026-06-01&to=2026-06-30&cover_min_days=7&cover_basis=trailing_days",
    );
    assert.deepEqual(filterPayloadFromSearchParams(params, { forceRefresh: true }), {
      site_id: ["s1", "s2"],
      from: "2026-06-01",
      to: "2026-06-30",
      cover_min_days: 7,
      cover_basis: "trailing_days",
      force_refresh: true,
    });
  });

  it("merges deep-analysis horizon into Insights URL for BI RLS parity", () => {
    const current = new URLSearchParams("currency=USD&site_id=old&from=2026-01-01");
    const next = mergeDeepAnalysisHorizonIntoSearchParams(current, {
      site_id: ["a", "b"],
      from: "2026-07-01",
      to: "2026-11-30",
      cover_min_days: 14,
      cover_basis: "trailing_days",
    });
    assert.equal(next.get("currency"), "USD");
    assert.deepEqual(next.getAll("site_id"), ["a", "b"]);
    assert.equal(next.get("from"), "2026-07-01");
    assert.equal(next.get("to"), "2026-11-30");
    assert.equal(next.get("cover_min_days"), "14");
    assert.equal(next.get("cover_basis"), "trailing_days");
  });
});
