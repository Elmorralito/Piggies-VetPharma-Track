import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  allHistoryEntryBucket,
  allowedBuckets,
  coerceAllHistoryBucket,
  resolveAllMonthBucket,
} from "./chartWindowBuckets.ts";

describe("resolveAllMonthBucket", () => {
  it("defaults Months → All to month when no bucket is set", () => {
    assert.equal(resolveAllMonthBucket("", 400), "month");
  });

  it("keeps an explicit week or day choice when the span allows it", () => {
    assert.equal(resolveAllMonthBucket("week", 400), "week");
    assert.equal(resolveAllMonthBucket("day", 90), "day");
  });

  it("returns month when month is requested", () => {
    assert.equal(resolveAllMonthBucket("month", 400), "month");
  });
});

describe("coerceAllHistoryBucket", () => {
  it("maps the legacy All-history week default to month", () => {
    assert.equal(coerceAllHistoryBucket("month", "", "week"), "month");
  });

  it("leaves week alone outside Months → All", () => {
    assert.equal(coerceAllHistoryBucket("week", "", "week"), "week");
    assert.equal(coerceAllHistoryBucket("month", "3", "week"), "week");
  });

  it("preserves day and month under All", () => {
    assert.equal(coerceAllHistoryBucket("month", "", "day"), "day");
    assert.equal(coerceAllHistoryBucket("month", "", "month"), "month");
  });
});

describe("allHistoryEntryBucket", () => {
  const yearBuckets = allowedBuckets({ windowUnit: "month", spanDays: 400 });
  const shortBuckets = allowedBuckets({ windowUnit: "month", spanDays: 90 });

  it("enters Months → All on month even when the prior mode was week", () => {
    assert.equal(allHistoryEntryBucket("week", yearBuckets), "month");
  });

  it("keeps day when the span still allows daily columns", () => {
    assert.ok(shortBuckets.includes("day"));
    assert.equal(allHistoryEntryBucket("day", shortBuckets), "day");
  });
});
