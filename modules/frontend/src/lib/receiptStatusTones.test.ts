import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  DEFAULT_RECEIPT_STATUS_ROW_TONES,
  mergeReceiptStatusRowTones,
  receiptRowToneClass,
} from "./receiptStatusTones";

describe("mergeReceiptStatusRowTones", () => {
  it("returns defaults when unset", () => {
    assert.deepEqual(mergeReceiptStatusRowTones(undefined), DEFAULT_RECEIPT_STATUS_ROW_TONES);
    assert.deepEqual(mergeReceiptStatusRowTones({}), DEFAULT_RECEIPT_STATUS_ROW_TONES);
  });

  it("merges known tones and ignores junk", () => {
    const merged = mergeReceiptStatusRowTones({
      needs_review: "danger",
      bogus: "warn",
      failed: "not-a-tone",
    });
    assert.equal(merged.needs_review, "danger");
    assert.equal(merged.failed, DEFAULT_RECEIPT_STATUS_ROW_TONES.failed);
  });
});

describe("receiptRowToneClass", () => {
  it("marks open rows", () => {
    assert.equal(receiptRowToneClass("warn", false), "vp-receipt-row vp-receipt-row--warn");
    assert.match(receiptRowToneClass("warn", true), /vp-receipt-row--open/);
  });
});
