import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  applyTagSuggestion,
  parseTagsInput,
  tagSuggestions,
  toggleTagInInput,
} from "./tags.ts";

describe("catalog tag helpers", () => {
  it("normalizes, deduplicates, and caps parsed tags", () => {
    assert.deepEqual(
      parseTagsInput("  AntiBiotic , Injectable; antibiotic ; "),
      ["antibiotic", "injectable"],
    );
  });

  it("toggles existing tenant tags cleanly in comma-separated text", () => {
    const added = toggleTagInInput("antibiotic", "Injectable");
    assert.equal(added, "antibiotic, injectable");
    assert.equal(toggleTagInInput(added, "antibiotic"), "injectable");
  });

  it("filters autocomplete suggestions by trailing fragment and excludes already committed tags", () => {
    const tenantTags = ["antibiotic", "anti-inflammatory", "injectable", "vitamin"];
    assert.deepEqual(
      tagSuggestions("injectable, anti", tenantTags),
      ["antibiotic", "anti-inflammatory"],
    );
    assert.deepEqual(tagSuggestions("injectable, ", tenantTags), [
      "antibiotic",
      "anti-inflammatory",
      "vitamin",
    ]);
  });

  it("applies chosen suggestion over trailing partial token", () => {
    assert.equal(
      applyTagSuggestion("injectable, ant", "antibiotic"),
      "injectable, antibiotic, ",
    );
  });
});
