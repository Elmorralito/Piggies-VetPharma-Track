import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { identificationNumberIssue } from "./supplierIdentification.ts";

describe("identificationNumberIssue numeric_check_digit", () => {
  it("accepts format-only values including verification digit 0", () => {
    assert.equal(identificationNumberIssue("100000001-0", "numeric_check_digit"), null);
    assert.equal(identificationNumberIssue("123456789-1", "numeric_check_digit"), null);
    assert.equal(identificationNumberIssue("900123456-8", "numeric_check_digit"), null);
  });

  it("rejects values that do not match the format", () => {
    assert.equal(identificationNumberIssue("12345678-1", "numeric_check_digit"), "numeric_check_digit");
    assert.equal(identificationNumberIssue("123456789", "numeric_check_digit"), "numeric_check_digit");
    assert.equal(identificationNumberIssue("123456789-12", "numeric_check_digit"), "numeric_check_digit");
  });
});
