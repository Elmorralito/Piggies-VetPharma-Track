import type { TableColumnDef } from "./types";

/** Collect unique normalized tags from many row-level tag lists. */
export function uniqueSortedTags(
  sources: Iterable<readonly string[] | undefined | null>,
): string[] {
  const set = new Set<string>();
  for (const list of sources) {
    for (const raw of list ?? []) {
      const tag = String(raw).trim();
      if (tag) set.add(tag);
    }
  }
  return [...set].sort((a, b) => a.localeCompare(b));
}

/**
 * PrefsTable select column for product tags.
 * Reuses the existing multi-select filter path — no PrefsTableControl changes needed.
 */
export function productTagsFilterColumn(
  label: string,
  tags: readonly string[],
  options?: {
    id?: string;
    defaultOrder?: number;
    /** Defaults to false so dense ops tables keep tags in the filter popover only. */
    defaultVisible?: boolean;
  },
): TableColumnDef {
  const id = options?.id ?? "tags";
  return {
    id,
    label,
    defaultOrder: options?.defaultOrder ?? 99,
    defaultVisible: options?.defaultVisible ?? false,
    dataType: "select",
    filterOptions: tags.map((tag) => ({ value: tag, label: tag })),
    filterable: tags.length > 0,
  };
}
