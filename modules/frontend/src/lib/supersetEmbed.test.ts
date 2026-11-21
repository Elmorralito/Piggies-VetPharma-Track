import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  buildSupersetEmbeddedUrl,
  resolveSupersetDashboardKind,
  sanitizeSupersetActionHref,
} from "./supersetEmbed.ts";

describe("supersetEmbed helpers", () => {
  it("maps insights routes to SupersetDashboardKind", () => {
    assert.equal(resolveSupersetDashboardKind("/insights"), "overview");
    assert.equal(resolveSupersetDashboardKind("/insights/purchasing"), "purchasing");
    assert.equal(resolveSupersetDashboardKind("/insights/monthly"), "monthly");
    assert.equal(resolveSupersetDashboardKind("/insights/stock"), "stock");
    assert.equal(resolveSupersetDashboardKind("/insights/waste"), "waste");
    assert.equal(resolveSupersetDashboardKind("/insights/expiry"), "expiry");
    assert.equal(resolveSupersetDashboardKind("/insights/balance"), "balance");
    assert.equal(resolveSupersetDashboardKind("/"), null);
  });

  it("builds embedded URL with forwarded filters, locale, and cost flag", () => {
    const params = new URLSearchParams("site_id=abc&cover_min_days=10&ignored=xyz");
    const url = buildSupersetEmbeddedUrl({
      supersetPublicUrl: "/bi/",
      dashboardId: "c0a8140c-0002-4000-8000-000000000002",
      searchParams: params,
      locale: "es_LATAM",
      costVisible: false,
      refreshSeq: 2,
    });
    assert.ok(url.startsWith("/bi/embedded/c0a8140c-0002-4000-8000-000000000002/?"));
    assert.ok(url.includes("locale=es"));
    assert.ok(url.includes("cost_visible=0"));
    assert.ok(url.includes("site_id=abc"));
    assert.ok(url.includes("cover_min_days=10"));
    assert.ok(url.includes("_r=2"));
    assert.ok(!url.includes("ignored=xyz"));
  });

  it("sanitizes action hrefs from embedded Superset tables", () => {
    assert.equal(
      sanitizeSupersetActionHref("/procurement?tab=orders&po_id=123"),
      "/procurement?tab=orders&po_id=123",
    );
    assert.equal(sanitizeSupersetActionHref("/transfers?source_site_id=1&item_id=2"), "/transfers?source_site_id=1&item_id=2");
    assert.equal(sanitizeSupersetActionHref("https://evil.example/phish"), null);
    assert.equal(sanitizeSupersetActionHref("//evil.example"), null);
    assert.equal(sanitizeSupersetActionHref("/api/auth/logout"), null);
  });
});
