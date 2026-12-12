import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { filterOptions, normalizeSearch, orderOptions } from "./selectOptions.ts";

const o = (value: string, label = value) => ({ value, label });

describe("selectOptions", () => {
  it("sorts A-Z by label, case/accent-insensitive, numeric-aware, placeholder first", () => {
    const sorted = orderOptions([o("z", "Zinc"), o("", "All"), o("b", "Bravo"), o("a", "alpha"), o("10", "Item 10"), o("2", "Item 2")]);
    assert.deepEqual(sorted.map((x) => x.label), ["All", "alpha", "Bravo", "Item 2", "Item 10", "Zinc"]);
  });
  it("keepOrder preserves declared order but still pins the placeholder", () => {
    const sorted = orderOptions([o("3", "Third"), o("", "All"), o("1", "First")], true);
    assert.deepEqual(sorted.map((x) => x.label), ["All", "Third", "First"]);
  });
  it("does not mutate its input", () => {
    const input = [o("b", "B"), o("a", "A")];
    orderOptions(input);
    assert.equal(input[0].label, "B");
  });
  it("filters ignoring case and accents; empty query returns all", () => {
    const opts = [o("e", "Écho"), o("b", "Bravo")];
    assert.deepEqual(filterOptions(opts, "ECHO").map((x) => x.value), ["e"]);
    assert.equal(filterOptions(opts, "  ").length, 2);
    assert.equal(filterOptions(opts, "zzz").length, 0);
    assert.equal(normalizeSearch("Café"), "cafe");
  });
});
