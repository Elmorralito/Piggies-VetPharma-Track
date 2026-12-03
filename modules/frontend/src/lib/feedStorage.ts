/**
 * Feed storage mode, bin entry-unit rules, and pure client-side weight preview.
 * Mirrors backend `domain/feed_mill/storage_mode.py` & `domain/feed_mill/weight.py`.
 * Kept free of `@/` runtime imports so `node --test` can load it directly.
 */

import type { BarnNode, BinNode, BinStorageKind, FeedStorageMode, InventoryItem, SiteNode } from "./types";

export const MASS_FACTORS_TO_KG: Readonly<Record<string, number>> = {
  kg: 1,
  g: 0.001,
  mg: 0.000001,
  ton: 1000,
  lb: 0.45359237,
};

export const VOLUME_FACTORS_TO_L: Readonly<Record<string, number>> = {
  L: 1,
  ml: 0.001,
  m3: 1000,
};

export type UnitOption = {
  code: string;
  name: string;
  type_id?: string;
  type_code: string;
};

export type WeightPreviewResult =
  | {
      ok: true;
      weight: string;
      factor: string;
      baseUom: string;
    }
  | {
      ok: false;
      reason: "invalid_quantity" | "missing_sack_weight" | "missing_bulk_density" | "not_convertible";
    };

export function effectiveBarnMode(
  barn: Pick<BarnNode, "feed_storage_mode" | "effective_feed_storage_mode"> | null | undefined,
  site: Pick<SiteNode, "feed_storage_mode"> | null | undefined,
): FeedStorageMode {
  if (barn?.effective_feed_storage_mode) return barn.effective_feed_storage_mode;
  if (barn?.feed_storage_mode) return barn.feed_storage_mode;
  return site?.feed_storage_mode ?? "both";
}

export function isBinAllowedForMode(
  storageKind: BinStorageKind | string | null | undefined,
  mode: FeedStorageMode,
): boolean {
  const kind = storageKind || "general";
  if (kind === "general") return true;
  if (mode === "both") return kind === "sack_storage" || kind === "hopper";
  if (mode === "sacks") return kind === "sack_storage";
  if (mode === "hoppers") return kind === "hopper";
  return false;
}

export function hopperCapacityKind(capacityUom: string | null | undefined): "mass" | "volume" | null {
  if (!capacityUom) return null;
  if (capacityUom in MASS_FACTORS_TO_KG) return "mass";
  if (capacityUom in VOLUME_FACTORS_TO_L) return "volume";
  return null;
}

function isFeedItem(item: Pick<InventoryItem, "item_class"> | null | undefined): boolean {
  return item?.item_class === "feed_ingredient";
}

/**
 * Return permitted consume UoMs per §3.2 entry-unit matrix.
 * Non-feed items keep strict same-type_id filtering.
 */
export function allowedConsumeUnitsForBin(
  bin: Pick<BinNode, "storage_kind" | "capacity_uom"> | null | undefined,
  units: readonly UnitOption[],
  item: Pick<InventoryItem, "item_class" | "base_uom"> | null | undefined,
): UnitOption[] {
  if (!item) return [...units];
  if (!isFeedItem(item)) {
    const base = units.find((u) => u.code === item.base_uom);
    return base?.type_id ? units.filter((u) => u.type_id === base.type_id) : [...units];
  }

  const kind = bin?.storage_kind ?? "general";
  if (kind === "hopper" && bin?.capacity_uom) {
    const match = units.find((u) => u.code === bin.capacity_uom);
    return match ? [match] : [{ code: bin.capacity_uom, name: bin.capacity_uom, type_code: hopperCapacityKind(bin.capacity_uom) ?? "mass" }];
  }
  if (kind === "sack_storage") {
    return units.filter((u) => u.code === "sack" || u.type_code === "mass" || u.code in MASS_FACTORS_TO_KG);
  }
  return units.filter(
    (u) =>
      u.code === "sack" ||
      u.type_code === "mass" ||
      u.type_code === "volume" ||
      u.code in MASS_FACTORS_TO_KG ||
      u.code in VOLUME_FACTORS_TO_L,
  );
}

/**
 * Return permitted receive / transfer-in UoMs per §3.2 entry-unit matrix.
 * Hoppers accept `sack`, mass units, and (if volume hopper) volume units.
 */
export function allowedInboundUnitsForBin(
  bin: Pick<BinNode, "storage_kind" | "capacity_uom"> | null | undefined,
  units: readonly UnitOption[],
  item: Pick<InventoryItem, "item_class" | "base_uom"> | null | undefined,
): UnitOption[] {
  if (!item || !isFeedItem(item)) {
    return allowedConsumeUnitsForBin(bin, units, item);
  }
  const kind = bin?.storage_kind ?? "general";
  if (kind === "sack_storage") {
    return units.filter((u) => u.code === "sack" || u.type_code === "mass" || u.code in MASS_FACTORS_TO_KG);
  }
  if (kind === "hopper") {
    const capKind = hopperCapacityKind(bin?.capacity_uom);
    if (capKind === "mass") {
      return units.filter((u) => u.code === "sack" || u.type_code === "mass" || u.code in MASS_FACTORS_TO_KG);
    }
    return units.filter(
      (u) =>
        u.code === "sack" ||
        u.type_code === "mass" ||
        u.type_code === "volume" ||
        u.code in MASS_FACTORS_TO_KG ||
        u.code in VOLUME_FACTORS_TO_L,
    );
  }
  return allowedConsumeUnitsForBin(bin, units, item);
}

/** Allowed physical count UoMs per §3.2: hoppers read ONLY in capacity_uom; sack storage reads sack/mass. */
export function allowedCountUnitsForBin(
  bin: Pick<BinNode, "storage_kind" | "capacity_uom"> | null | undefined,
  units: readonly UnitOption[],
  item: Pick<InventoryItem, "item_class" | "base_uom"> | null | undefined,
): UnitOption[] {
  return allowedConsumeUnitsForBin(bin, units, item);
}

function formatDecimal6(num: number): string {
  const fixed = num.toFixed(6);
  return fixed.replace(/\.?0+$/, "");
}

export function formatFeedQty(
  val: string | number | null | undefined,
  digits = 2,
  emptyFallback = "—",
): string {
  if (val == null || val === "") return emptyFallback;
  const n = Number(val);
  return Number.isFinite(n)
    ? n.toLocaleString(undefined, { maximumFractionDigits: digits })
    : String(val);
}

export function findBinInTree(siteTree: SiteNode | null | undefined, binId: string): BinNode | null {
  if (!siteTree || !binId) return null;
  for (const barn of siteTree.barns) {
    for (const pen of barn.pens) {
      const bin = pen.bins.find((b) => b.id === binId);
      if (bin) return bin;
    }
  }
  return null;
}

/**
 * Pure client-side conversion preview matching `domain/feed_mill/weight.py`.
 * Server remains the authoritative source of truth at write time.
 */
export function previewBaseWeight(params: {
  quantity: string | number;
  enteredUom: string;
  baseUom: string;
  sackWeight?: string | number | null;
  bulkDensity?: string | number | null;
}): WeightPreviewResult {
  const qty = typeof params.quantity === "number" ? params.quantity : Number(params.quantity);
  if (!Number.isFinite(qty) || qty <= 0) {
    return { ok: false, reason: "invalid_quantity" };
  }
  const entered = params.enteredUom.trim();
  const base = params.baseUom.trim();
  const baseMassKg = MASS_FACTORS_TO_KG[base];
  if (!entered || !baseMassKg) {
    return { ok: false, reason: "not_convertible" };
  }

  if (entered === base) {
    return { ok: true, weight: formatDecimal6(qty), factor: "1", baseUom: base };
  }

  if (entered === "sack") {
    const sw = params.sackWeight != null && params.sackWeight !== "" ? Number(params.sackWeight) : NaN;
    if (!Number.isFinite(sw) || sw <= 0) {
      return { ok: false, reason: "missing_sack_weight" };
    }
    return {
      ok: true,
      weight: formatDecimal6(qty * sw),
      factor: formatDecimal6(sw),
      baseUom: base,
    };
  }

  if (entered in MASS_FACTORS_TO_KG) {
    const factor = MASS_FACTORS_TO_KG[entered] / baseMassKg;
    return {
      ok: true,
      weight: formatDecimal6(qty * factor),
      factor: formatDecimal6(factor),
      baseUom: base,
    };
  }

  if (entered in VOLUME_FACTORS_TO_L) {
    const bd = params.bulkDensity != null && params.bulkDensity !== "" ? Number(params.bulkDensity) : NaN;
    if (!Number.isFinite(bd) || bd <= 0) {
      return { ok: false, reason: "missing_bulk_density" };
    }
    // bulk_density is in kg/L; convert entered volume to L -> kg -> item base_uom.
    const factor = (VOLUME_FACTORS_TO_L[entered] * bd) / baseMassKg;
    return {
      ok: true,
      weight: formatDecimal6(qty * factor),
      factor: formatDecimal6(factor),
      baseUom: base,
    };
  }

  return { ok: false, reason: "not_convertible" };
}

/** Trim and casefold a stage code. Blank or missing codes are null. Mirrors the backend routing rule. */
export function normalizeStageCode(code: string | null | undefined): string | null {
  const folded = (code ?? "").trim().toLowerCase();
  return folded || null;
}

/**
 * Ids of the barns that run a receipt line's feed stage, in the order given.
 * Stage codes are admin-defined, so this is code equality only. A barn passes its effective stage
 * (the tree already resolves inheritance). No stage, or a stage no barn runs, gives an empty list.
 */
export function barnsForStage(
  stage: string | null | undefined,
  barns: ReadonlyArray<{ id: string; production_stage_code?: string | null }>,
): string[] {
  const wanted = normalizeStageCode(stage);
  if (wanted === null) return [];
  return barns.filter((barn) => normalizeStageCode(barn.production_stage_code) === wanted).map((barn) => barn.id);
}

/** Largest delivery weight the API takes, in kg. */
export const MAX_DELIVERY_WEIGHT_KG = 1_000_000;

/** Mass units the delivery-weight field accepts. The API always takes kilograms. */
export type DeliveryWeightUnit = "kg" | "lb" | "ton";

/**
 * Kilograms from what the user typed and the unit they chose (kg, lb, or ton).
 * Digits with one optional decimal point or comma (``1234.5``, ``1234,5``). Anything else,
 * including thousand separators, zero, and values past the API cap after conversion, is null.
 */
export function parseDeliveryWeightKg(text: string, unit: DeliveryWeightUnit = "kg"): number | null {
  const trimmed = text.trim();
  if (!/^\d+(?:[.,]\d+)?$/.test(trimmed)) return null;
  const value = Number(trimmed.replace(",", "."));
  const factor = MASS_FACTORS_TO_KG[unit];
  if (!Number.isFinite(value) || value <= 0 || factor === undefined) return null;
  const kg = value * factor;
  return kg <= MAX_DELIVERY_WEIGHT_KG ? kg : null;
}
