import assert from "node:assert/strict";
import test from "node:test";

import { aggregateRowsByCost, type PricedLine } from "./balanceAggregate.ts";
import type { TrackingRow } from "./types.ts";

const metric = { current: "0", baseline: null, lower: null, upper: null, status: "within" as const, history: [] };

function row(itemId: string, ordered: string[], consumed: string[]): TrackingRow {
  return {
    item_id: itemId,
    item_code: itemId,
    item_name: itemId,
    quantity_uom: "kg",
    site_id: "s1",
    site_code: "HQ",
    site_name: "HQ",
    period_start: "2026-01-01",
    period_end: "2026-02-01",
    period_complete: true,
    has_alert: false,
    consumed: metric,
    ordered: metric,
    received: metric,
    received_from_suppliers: "0",
    received_from_transfers: "0",
    chart: ordered.map((qty, index) => ({
      period_start: `2026-0${index + 1}-01`,
      ordered: qty,
      received: qty,
      consumed: consumed[index],
    })),
  };
}

const labels = { itemCode: "ALL", itemName: "All products", siteCode: "HQ", siteName: "HQ" };

test("sums mixed-unit products as cost per bucket", () => {
  const lines: PricedLine[] = [
    // 100 kg for 1000 → 10 per kg
    { itemId: "a", siteId: "s1", day: "2026-01-10", qty: 100, unitCost: 10, currency: "COP" },
    // 4 sacks (200 kg base) for 4 × 100 = 400 → 2 per base unit
    { itemId: "b", siteId: "s1", day: "2026-01-12", qty: 4, unitCost: 100, currency: "COP" },
  ];
  const result = aggregateRowsByCost(
    [row("a", ["100", "0"], ["10", "10"]), row("b", ["200", "0"], ["20", "20"])],
    lines,
    labels,
  );
  assert.ok(result);
  assert.equal(result.productCount, 2);
  assert.equal(result.row.quantity_uom, "COP");
  assert.equal(result.row.chart[0].ordered, "1400");
  assert.equal(result.row.chart[0].consumed, String(10 * 10 + 20 * 2));
});

test("returns null when only one product can be priced", () => {
  const lines: PricedLine[] = [{ itemId: "a", siteId: "s1", day: "2026-01-10", qty: 1, unitCost: 1, currency: "COP" }];
  assert.equal(aggregateRowsByCost([row("a", ["1"], ["1"]), row("b", ["1"], ["1"])], lines, labels), null);
});
