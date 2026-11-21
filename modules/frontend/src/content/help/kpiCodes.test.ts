import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";

/**
 * Codes from domain/configuration/catalog.py (INSIGHTS_KPI_CODES and PANEL_KPI_CODES).
 * Each one has to appear in both help locales, because admins type them into the card list.
 */
const KPI_CODES = [
  "received_spend",
  "consumed_cost",
  "excess_value",
  "waste",
  "expiring",
  "received_qty",
  "consumed_qty",
  "excess_cover",
  "waste_qty",
  "expiring_lots",
  "alerts_above",
  "alerts_below",
  "stock_outs",
  "replenishment_or_baseline",
  "insufficient_history",
] as const;

describe("Insights KPI codes have help in both locales", () => {
  it("en_US and es_LATAM include every code", () => {
    for (const file of ["en_US.ts", "es_LATAM.ts"] as const) {
      const text = readFileSync(new URL(`./${file}`, import.meta.url), "utf8");
      const missing = KPI_CODES.filter((code) => !text.includes(`\`${code}\``));
      assert.deepEqual(missing, [], file);
    }
  });
});
