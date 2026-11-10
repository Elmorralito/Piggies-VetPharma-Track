import assert from "node:assert/strict";
import test from "node:test";

import { cutOfRange, monthCuts, monthsInRange } from "./monthCuts.ts";

const today = new Date(2026, 10, 9);

test("the current month is open and runs through today; earlier months are closed", () => {
  const cuts = monthCuts(today, 3);
  assert.deepEqual(cuts[0], { key: "2026-11", from: "2026-11-01", to: "2026-11-09", open: true });
  assert.deepEqual(cuts[1], { key: "2026-10", from: "2026-10-01", to: "2026-10-31", open: false });
  assert.deepEqual(cuts[2], { key: "2026-09", from: "2026-09-01", to: "2026-09-30", open: false });
});

test("months cross the year boundary", () => {
  const cuts = monthCuts(new Date(2026, 0, 15), 2);
  assert.equal(cuts[1].key, "2025-12");
  assert.equal(cuts[1].to, "2025-12-31");
});

test("a range that matches a month cut names it; anything else is custom", () => {
  assert.equal(cutOfRange("2026-10-01", "2026-10-31", today), "2026-10");
  assert.equal(cutOfRange("2026-11-01", "2026-11-09", today), "2026-11");
  assert.equal(cutOfRange("2026-11-01", "2026-11-30", today), "2026-11");
  assert.equal(cutOfRange("2026-10-02", "2026-10-31", today), "");
  assert.equal(cutOfRange("2026-10-01", "2026-10-20", today), "");
  assert.equal(cutOfRange("", "", today), "");
});

test("a range lists each month it touches, closed or open, and flags partial closed months", () => {
  assert.deepEqual(monthsInRange("2026-09-15", "2026-11-09", today), [
    { key: "2026-09", closed: true, partial: true },
    { key: "2026-10", closed: true, partial: false },
    { key: "2026-11", closed: false, partial: false },
  ]);
  assert.deepEqual(monthsInRange("2026-11-09", "2026-10-01", today), []);
});
