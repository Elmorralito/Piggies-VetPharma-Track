import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { mergeMonthlyProducts } from "./monthlyProducts.ts";

describe("mergeMonthlyProducts", () => {
  it("keeps one row when the same product was bought in two units", () => {
    const [product] = mergeMonthlyProducts([
      {
        item_id: "nuflor",
        item_code: "e58be30f",
        item_name: "NUFLOR INY X 100ML",
        item_class: "medication",
        quantity_uom: "ea",
        cells: [{ lines: 1, quantity: "1", money: [{ currency: "COP", amount: "329105" }] }],
      },
      {
        item_id: "nuflor",
        item_code: "e58be30f",
        item_name: "NUFLOR INY X 100ML",
        item_class: "medication",
        quantity_uom: "ml",
        cells: [{ lines: 1, quantity: "1", money: [{ currency: "COP", amount: "0" }] }],
      },
    ]);
    assert.equal(product.item_code, "e58be30f");
    assert.equal(product.cells[0].lines, 2);
    assert.equal(product.cells[0].money?.[0].amount, "329105");
    assert.deepEqual(
      product.cells[0].quantities?.map((part) => `${part.quantity} ${part.uom}`),
      ["1 ea", "1 ml"],
    );
  });

  it("adds quantities that already share a unit", () => {
    const [product] = mergeMonthlyProducts([
      {
        item_id: "item",
        item_code: "a",
        item_name: "A",
        item_class: "medication",
        quantity_uom: "ml",
        cells: [{ lines: 2, quantity: "5", quantities: [{ uom: "ml", quantity: "2" }, { uom: "ML", quantity: "3" }] }],
      },
    ]);
    assert.equal(product.quantity_uom, "ml");
    assert.deepEqual(product.cells[0].quantities, [{ uom: "ml", quantity: "5" }]);
  });
});
