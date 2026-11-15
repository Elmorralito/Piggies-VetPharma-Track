import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { formatDate, formatDateTime } from "./formatDate.ts";

describe("formatDate", () => {
  it("formats ISO calendar days in locale order without shifting the day", () => {
    assert.equal(formatDate("2026-10-30", "es_LATAM"), "30/10/2026");
    assert.equal(formatDate("2026-10-30", "en_US"), "10/30/2026");
  });

  it("returns the empty marker when missing", () => {
    assert.equal(formatDate(null, "es_LATAM"), "—");
    assert.equal(formatDate("", "en_US", "none"), "none");
  });
});

describe("formatDateTime", () => {
  it("uses the same date shape plus a 24h clock", () => {
    const value = "2026-11-14T16:35:00.000Z";
    assert.match(formatDateTime(value, "es_LATAM"), /^\d{2}\/\d{2}\/2026 · \d{2}:\d{2}$/);
    assert.match(formatDateTime(value, "en_US"), /^\d{2}\/\d{2}\/2026 · \d{2}:\d{2}$/);
  });

  it("returns the empty marker when missing", () => {
    assert.equal(formatDateTime(undefined, "es_LATAM"), "—");
  });
});
