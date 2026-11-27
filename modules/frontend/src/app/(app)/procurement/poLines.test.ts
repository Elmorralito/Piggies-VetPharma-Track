import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  applyItemDefaultsToPoLine,
  createEmptyPoLine,
  serializePoLineDrafts,
} from "./poLines.ts";

describe("procurement multi-line PO draft helpers", () => {
  it("applies item UoM, price, and currency defaults without clobbering manual cost", () => {
    const initial = { ...createEmptyPoLine("1"), item_id: "i-1", unit_cost: "12.50" };
    const updated = applyItemDefaultsToPoLine(initial, {
      base_uom: "ml",
      unit_price: "9.00",
      currency: "cop",
    });
    assert.equal(updated.qty_uom, "ml");
    assert.equal(updated.unit_cost, "12.50");
    assert.equal(updated.currency, "COP");
  });

  it("serializes multiple PO lines with sequential 1-based line_number after removal", () => {
    const line1 = {
      key: "1",
      item_id: "item-a",
      qty_ordered: "10",
      qty_uom: "ea",
      unit_cost: "5.25",
      currency: "USD",
    };
    const line2 = {
      key: "3",
      item_id: "item-b",
      qty_ordered: "25",
      qty_uom: "kg",
      unit_cost: "1800",
      currency: "cop",
    };
    assert.deepEqual(serializePoLineDrafts([line1, line2]), [
      {
        item_id: "item-a",
        line_number: 1,
        qty_ordered: "10",
        qty_uom: "ea",
        unit_cost: "5.25",
        currency: "USD",
      },
      {
        item_id: "item-b",
        line_number: 2,
        qty_ordered: "25",
        qty_uom: "kg",
        unit_cost: "1800",
        currency: "COP",
      },
    ]);
  });
});
