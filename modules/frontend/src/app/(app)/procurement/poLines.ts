export type PoLineDraft = {
  key: string;
  item_id: string;
  qty_ordered: string;
  qty_uom: string;
  unit_cost: string;
  currency: string;
};

export type PoLinePayload = {
  item_id: string;
  line_number: number;
  qty_ordered: string;
  qty_uom: string;
  unit_cost: string;
  currency: string;
};

export function createEmptyPoLine(key: string): PoLineDraft {
  return {
    key,
    item_id: "",
    qty_ordered: "",
    qty_uom: "",
    unit_cost: "",
    currency: "USD",
  };
}

export function applyItemDefaultsToPoLine(
  line: PoLineDraft,
  item: { base_uom: string; unit_price?: string | null; currency?: string | null } | undefined,
): PoLineDraft {
  if (!item) return line;
  return {
    ...line,
    qty_uom: item.base_uom || line.qty_uom,
    unit_cost: line.unit_cost.trim() ? line.unit_cost : (item.unit_price ?? ""),
    currency: item.currency?.trim() ? item.currency.trim().toUpperCase() : line.currency,
  };
}

export function serializePoLineDrafts(lines: readonly PoLineDraft[]): PoLinePayload[] {
  return lines.map((line, index) => ({
    item_id: line.item_id.trim(),
    line_number: index + 1,
    qty_ordered: line.qty_ordered.trim(),
    qty_uom: line.qty_uom.trim(),
    unit_cost: line.unit_cost.trim(),
    currency: (line.currency.trim() || "USD").toUpperCase(),
  }));
}
