import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  bandAlertDeepLinks,
  compareAlertRows,
  panelFourthCard,
  resolveGuidanceKey,
  resolveLandingRoute,
} from "./insightsTriage.ts";
import type { AuthContext, TrackingRow } from "./types.ts";

function metric(status: TrackingRow["ordered"]["status"], current = "10", lower = "5", upper = "8") {
  return {
    current,
    baseline: "6",
    lower,
    upper,
    status,
    history: [] as Array<{ period_start: string; quantity: string }>,
  };
}

function row(partial: Partial<TrackingRow> = {}): TrackingRow {
  return {
    item_id: "item-1",
    item_code: "VAX",
    item_name: "Vaccine",
    quantity_uom: "dose",
    site_id: "site-1",
    site_code: "N",
    site_name: "North",
    period_start: "2026-01-01",
    period_end: "2026-01-07",
    period_complete: false,
    has_alert: true,
    ordered: metric("within"),
    received: metric("within"),
    consumed: metric("within"),
    received_from_suppliers: "0",
    received_from_transfers: "0",
    chart: [],
    ...partial,
  };
}

function auth(roles: string[]): AuthContext {
  return {
    tenant_id: "t",
    user_id: "u",
    email: "u@example.com",
    role_codes: roles,
    site_role_grants: roles.map((role_code) => ({ role_code, site_id: "site-1" })),
    site_permissions: roles.includes("director")
      ? [{ site_id: "site-1", permissions: ["insights.view"] }]
      : [],
  };
}

describe("resolveGuidanceKey", () => {
  it("maps band metric and status to the strategy key", () => {
    assert.equal(resolveGuidanceKey("ordered", "above"), "ordered.above");
    assert.equal(resolveGuidanceKey("received", "below"), "received.below");
    assert.equal(resolveGuidanceKey("consumed", "insufficient_history"), "insufficient_history");
    assert.equal(resolveGuidanceKey("ordered", "within"), null);
  });
});

describe("compareAlertRows", () => {
  it("orders above before below, then by distance, site, item", () => {
    const aboveFar = row({
      item_code: "B",
      site_code: "S1",
      ordered: metric("above", "20", "5", "8"),
    });
    const aboveNear = row({
      item_code: "A",
      site_code: "S1",
      ordered: metric("above", "9", "5", "8"),
    });
    const below = row({
      item_code: "A",
      site_code: "S1",
      ordered: metric("below", "1", "5", "8"),
    });
    const sorted = [below, aboveNear, aboveFar].sort(compareAlertRows);
    assert.deepEqual(
      sorted.map((r) => r.item_code + r.ordered.status),
      ["Babove", "Aabove", "Abelow"],
    );
  });
});

describe("bandAlertDeepLinks", () => {
  it("builds procurement primary for ordered.above and gates replenishment", () => {
    const alert = row({ ordered: metric("above", "12", "5", "8") });
    const links = bandAlertDeepLinks(alert, true);
    assert.equal(links[0]?.href, "/procurement?tab=orders&item_id=item-1&site_id=site-1&status=open");
    assert.ok(links.some((link) => link.href === "/replenishment?item_id=item-1"));
  });

  it("builds ledger primary for consumed alerts with a searchable item code", () => {
    const alert = row({ consumed: metric("below", "1", "5", "8"), period_complete: true });
    const links = bandAlertDeepLinks(alert, false);
    assert.equal(
      links[0]?.href,
      "/ledger?item_id=item-1&item_code=VAX&site_id=site-1&movement_type=consumption&from=2026-01-01&to=2026-01-07",
    );
    assert.ok(!links.some((link) => link.href.startsWith("/replenishment")));
  });
});

describe("panelFourthCard", () => {
  it("prefers drafts when replenishment reports a count", () => {
    assert.deepEqual(panelFourthCard({ replenishment_drafts: 3, insufficient_history: 9 }), {
      href: "/replenishment",
      count: 3,
      kind: "drafts",
    });
  });

  it("falls back to rows without a baseline when drafts are hidden", () => {
    assert.deepEqual(panelFourthCard({ replenishment_drafts: null, insufficient_history: 4 }), {
      href: "/insights/balance?period=current",
      count: 4,
      kind: "baseline",
    });
  });
});

describe("resolveLandingRoute", () => {
  it("sends directors to /insights and others to /", () => {
    assert.equal(resolveLandingRoute(auth(["director"])), "/insights");
    assert.equal(resolveLandingRoute(auth(["approver"])), "/");
  });

  it("honors an explicit return path over the role map", () => {
    assert.equal(
      resolveLandingRoute(auth(["director"]), { explicitNext: "/procurement?tab=orders" }),
      "/procurement?tab=orders",
    );
  });

  it("falls back to / when a mapped Insights landing is forbidden", () => {
    const visitor = auth(["barn_staff"]);
    assert.equal(
      resolveLandingRoute(visitor, { map: { barn_staff: "/insights" } }),
      "/",
    );
  });
});
