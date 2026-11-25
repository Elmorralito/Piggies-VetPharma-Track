import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  buildSupersetEmbeddedUrl,
  buildSupersetUrlParams,
  resolveSupersetDashboardKind,
  resolveSupersetDomain,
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

  it("resolves relative /bi against page origin for the embedded SDK", () => {
    assert.equal(resolveSupersetDomain("/bi/", "https://piggies.lab.papita"), "https://piggies.lab.papita/bi");
    assert.equal(
      resolveSupersetDomain("https://bi.example.com/bi", "https://ignored.example"),
      "https://bi.example.com/bi",
    );
  });

  it("builds urlParams and legacy embedded URL with forwarded filters", () => {
    const params = new URLSearchParams("site_id=abc&cover_min_days=10&ignored=xyz");
    const urlParams = buildSupersetUrlParams({
      searchParams: params,
      locale: "es_LATAM",
      costVisible: false,
      refreshSeq: 2,
    });
    assert.equal(urlParams.locale, "es");
    assert.equal(urlParams.cost_visible, "0");
    assert.equal(urlParams.site_id, "abc");
    assert.equal(urlParams.cover_min_days, "10");
    assert.equal(urlParams._r, "2");
    assert.equal(urlParams.ignored, undefined);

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
    assert.ok(url.includes("site_id=abc"));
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
