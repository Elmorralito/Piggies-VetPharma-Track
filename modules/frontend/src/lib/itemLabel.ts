import type { InventoryItem } from "@/lib/types";

/** Select / list label: code — name (class · uom). */
export function itemOptionLabel(item: InventoryItem): string {
  const bits = [item.item_class, item.base_uom].filter(Boolean);
  const suffix = bits.length > 0 ? ` (${bits.join(" · ")})` : "";
  return `${item.code} — ${item.name}${suffix}`;
}

/** Short line for count lists when space is tight. */
export function itemShortLabel(item: InventoryItem | undefined, fallbackId: string): string {
  if (!item) return fallbackId.slice(0, 8);
  return item.name === item.code ? item.code : `${item.code} — ${item.name}`;
}

export function itemSecondaryBits(item: InventoryItem): string[] {
  const bits: string[] = [item.item_class, item.base_uom];
  if (item.presentation) bits.push(item.presentation);
  if (item.supplier_sku) bits.push(`SKU ${item.supplier_sku}`);
  if (item.stage_applicability) bits.push(item.stage_applicability);
  return bits;
}
