import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { sparkValues } from "./insightsKpisSpark.ts";

describe("sparkValues", () => {
  it("builds a series spark for one currency", () => {
    const spark = sparkValues(
      [
        { bucket_start: "2026-01-01", money: [{ currency: "USD", amount: "10" }] },
        { bucket_start: "2026-01-08", money: [{ currency: "USD", amount: "20" }] },
        { bucket_start: "2026-01-15", money: [{ currency: "USD", amount: "15" }] },
      ],
      [{ currency: "USD", amount: "15", previous: "12" }],
    );
    assert.deepEqual(spark, [10, 20, 15]);
  });

  it("falls back to prior→current when series is missing", () => {
    const spark = sparkValues(undefined, [{ currency: "COP", amount: "200", previous: "100" }]);
    assert.deepEqual(spark, [100, 200]);
  });

  it("returns null when there is nothing comparable", () => {
    assert.equal(sparkValues(undefined, [{ currency: "USD", amount: "10" }]), null);
    assert.equal(sparkValues([{ bucket_start: "2026-01-01", money: [{ currency: "USD", amount: "1" }] }], null), null);
  });
});
