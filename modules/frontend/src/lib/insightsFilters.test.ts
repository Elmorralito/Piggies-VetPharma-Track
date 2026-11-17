import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  filterPayloadFromSearchParams,
  filtersFromSearchParams,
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
});
