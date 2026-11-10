import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { buildMonthlyPurchasesSheet } from "./monthlyPurchasesSheet.ts";

const copy = {
  code: "Code",
  product: "Product",
  uom: "UoM",
  total: "Total",
  allProducts: "All products shown",
  title: "Purchases month by month, by product",
};

describe("buildMonthlyPurchasesSheet", () => {
  it("exports money columns with a totals row", () => {
    const sheet = buildMonthlyPurchasesSheet({
      metric: "money",
      months: ["2026-06", "2026-07"],
      monthLabels: ["Jun 2026", "Jul 2026"],
      rows: [
        {
          item_code: "a1",
          item_name: "Baytril",
          quantity_uom: "ml",
          figures: [new Map([["COP", 1000]]), new Map([["COP", 2500]])],
        },
        {
          item_code: "b2",
          item_name: "Unused",
          quantity_uom: "ea",
          figures: [new Map(), new Map()],
        },
      ],
      copy,
    });
    assert.deepEqual(sheet.rows[0], ["Code", "Product", "Jun 2026", "Jul 2026", "Total"]);
    assert.deepEqual(sheet.rows[1], ["a1", "Baytril", 1000, 2500, 3500]);
    assert.deepEqual(sheet.rows[2], ["b2", "Unused", "", "", ""]);
    assert.deepEqual(sheet.rows[3], ["All products shown", "", 1000, 2500, 3500]);
  });

  it("adds UoM for quantity and skips the footer total", () => {
    const sheet = buildMonthlyPurchasesSheet({
      metric: "quantity",
      months: ["2026-06"],
      monthLabels: ["Jun 2026"],
      rows: [
        {
          item_code: "a1",
          item_name: "Baytril",
          quantity_uom: "ml",
          figures: [new Map([["", 3]])],
        },
      ],
      copy,
    });
    assert.deepEqual(sheet.rows[0], ["Code", "Product", "UoM", "Jun 2026", "Total"]);
    assert.deepEqual(sheet.rows[1], ["a1", "Baytril", "ml", 3, 3]);
    assert.equal(sheet.rows.length, 2);
  });

  it("splits multi-currency money into labeled columns", () => {
    const sheet = buildMonthlyPurchasesSheet({
      metric: "money",
      months: ["2026-06"],
      monthLabels: ["Jun 2026"],
      rows: [
        {
          item_code: "a1",
          item_name: "Mixed",
          quantity_uom: "ea",
          figures: [new Map([["COP", 10], ["USD", 2]])],
        },
      ],
      copy,
    });
    assert.deepEqual(sheet.rows[0], [
      "Code",
      "Product",
      "Jun 2026 (COP)",
      "Jun 2026 (USD)",
      "Total (COP)",
      "Total (USD)",
    ]);
    assert.deepEqual(sheet.rows[1], ["a1", "Mixed", 10, 2, 10, 2]);
  });

  it("splits a product bought in two units into labeled quantity columns", () => {
    const sheet = buildMonthlyPurchasesSheet({
      metric: "quantity",
      months: ["2026-08"],
      monthLabels: ["Aug 2026"],
      rows: [
        {
          item_code: "e58be30f",
          item_name: "NUFLOR",
          quantity_uom: "ml",
          figures: [new Map([["ea", 1], ["ml", 1]])],
        },
      ],
      copy,
    });
    assert.deepEqual(sheet.rows[0], ["Code", "Product", "Aug 2026 (ea)", "Aug 2026 (ml)", "Total (ea)", "Total (ml)"]);
    assert.deepEqual(sheet.rows[1], ["e58be30f", "NUFLOR", 1, 1, 1, 1]);
  });
});
