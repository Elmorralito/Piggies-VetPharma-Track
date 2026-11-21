import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { receiptRowToneClass } from "./receiptStatusTones.ts";

describe("receiptRowToneClass", () => {
  it("marks tone and open rows", () => {
    assert.equal(receiptRowToneClass("warn", false), "vp-receipt-row vp-receipt-row--warn");
    assert.match(receiptRowToneClass("warn", true), /vp-receipt-row--open/);
  });
});
