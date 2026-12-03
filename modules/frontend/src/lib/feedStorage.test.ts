import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  allowedConsumeUnitsForBin,
  allowedInboundUnitsForBin,
  barnsForStage,
  effectiveBarnMode,
  isBinAllowedForMode,
  parseDeliveryWeightKg,
  previewBaseWeight,
  type UnitOption,
} from "./feedStorage.ts";

const UNITS: UnitOption[] = [
  { code: "kg", name: "Kilogram", type_id: "t-mass", type_code: "mass" },
  { code: "ton", name: "Metric ton", type_id: "t-mass", type_code: "mass" },
  { code: "lb", name: "Pound", type_id: "t-mass", type_code: "mass" },
  { code: "L", name: "Liter", type_id: "t-vol", type_code: "volume" },
  { code: "m3", name: "Cubic meter", type_id: "t-vol", type_code: "volume" },
  { code: "sack", name: "Sack", type_id: "t-pack", type_code: "packaging" },
  { code: "ea", name: "Each", type_id: "t-count", type_code: "count" },
];

describe("feedStorage conversion preview and mode rules", () => {
  it("reproduces worked examples A-C conversions accurately", () => {
    const sacks = previewBaseWeight({
      quantity: "40",
      enteredUom: "sack",
      baseUom: "kg",
      sackWeight: "40",
      bulkDensity: "0.62",
    });
    assert.deepEqual(sacks, { ok: true, weight: "1600", factor: "40", baseUom: "kg" });

    const bulkTon = previewBaseWeight({
      quantity: "2.5",
      enteredUom: "ton",
      baseUom: "kg",
    });
    assert.deepEqual(bulkTon, { ok: true, weight: "2500", factor: "1000", baseUom: "kg" });

    const volL = previewBaseWeight({
      quantity: "500",
      enteredUom: "L",
      baseUom: "kg",
      bulkDensity: "0.62",
    });
    assert.deepEqual(volL, { ok: true, weight: "310", factor: "0.62", baseUom: "kg" });

    const volM3 = previewBaseWeight({
      quantity: "2",
      enteredUom: "m3",
      baseUom: "kg",
      bulkDensity: "0.62",
    });
    assert.deepEqual(volM3, { ok: true, weight: "1240", factor: "620", baseUom: "kg" });
  });

  it("fails closed when sack weight or bulk density is missing", () => {
    const noSack = previewBaseWeight({ quantity: "5", enteredUom: "sack", baseUom: "kg" });
    assert.deepEqual(noSack, { ok: false, reason: "missing_sack_weight" });

    const noDensity = previewBaseWeight({ quantity: "100", enteredUom: "L", baseUom: "kg" });
    assert.deepEqual(noDensity, { ok: false, reason: "missing_bulk_density" });
  });

  it("enforces entry-unit matrix and mode inheritance", () => {
    const feedItem = { item_class: "feed_ingredient", base_uom: "kg" };
    const volHopper = { storage_kind: "hopper" as const, capacity_uom: "L" };
    const sackBin = { storage_kind: "sack_storage" as const, capacity_uom: null };

    assert.deepEqual(
      allowedConsumeUnitsForBin(volHopper, UNITS, feedItem).map((u) => u.code),
      ["L"],
    );
    assert.deepEqual(
      allowedConsumeUnitsForBin(sackBin, UNITS, feedItem).map((u) => u.code),
      ["kg", "ton", "lb", "sack"],
    );
    assert.equal(
      allowedInboundUnitsForBin(volHopper, UNITS, feedItem).some((u) => u.code === "sack"),
      true,
    );

    assert.equal(effectiveBarnMode({ feed_storage_mode: null }, { feed_storage_mode: "sacks" }), "sacks");
    assert.equal(effectiveBarnMode({ feed_storage_mode: "hoppers" }, { feed_storage_mode: "sacks" }), "hoppers");
    assert.equal(isBinAllowedForMode("hopper", "sacks"), false);
    assert.equal(isBinAllowedForMode("sack_storage", "sacks"), true);
    assert.equal(isBinAllowedForMode("general", "sacks"), true);
  });
});

describe("barnsForStage", () => {
  const barns = [
    { id: "b1", production_stage_code: "prebaiting" },
    { id: "b2", production_stage_code: " Prebaiting " },
    { id: "b3", production_stage_code: "nursery" },
    { id: "b4", production_stage_code: null },
    { id: "b5" },
  ];

  it("returns every barn that runs the stage, in order, ignoring case and spaces", () => {
    assert.deepEqual(barnsForStage("PREBAITING", barns), ["b1", "b2"]);
    assert.deepEqual(barnsForStage("nursery", barns), ["b3"]);
  });

  it("returns nothing for a missing, blank, or unrun stage", () => {
    assert.deepEqual(barnsForStage(null, barns), []);
    assert.deepEqual(barnsForStage(undefined, barns), []);
    assert.deepEqual(barnsForStage("  ", barns), []);
    assert.deepEqual(barnsForStage("sow", barns), []);
    assert.deepEqual(barnsForStage("prebaiting", []), []);
  });
});

describe("parseDeliveryWeightKg", () => {
  it("reads a plain number with a decimal point or comma", () => {
    assert.equal(parseDeliveryWeightKg("400"), 400);
    assert.equal(parseDeliveryWeightKg(" 1234.5 "), 1234.5);
    assert.equal(parseDeliveryWeightKg("1234,5"), 1234.5);
  });

  it("converts lb and ton into kilograms", () => {
    assert.equal(parseDeliveryWeightKg("1", "ton"), 1000);
    assert.equal(parseDeliveryWeightKg("0,5", "ton"), 500);
    assert.ok(Math.abs((parseDeliveryWeightKg("100", "lb") ?? 0) - 45.359237) < 1e-6);
  });

  it("refuses anything it would have to guess at", () => {
    for (const text of ["", "  ", "abc", "0", "0,0", "-5", "1.234,5", "1,234.5", "1e3", "12 kg", "1000001"]) {
      assert.equal(parseDeliveryWeightKg(text), null, text);
    }
    assert.equal(parseDeliveryWeightKg("1000000"), 1_000_000);
    assert.equal(parseDeliveryWeightKg("1001", "ton"), null);
  });
});
