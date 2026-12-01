import type {
  TableColumnDef,
  TableColumnFilter,
  TableColumnFilterMap,
  TablePrefsState,
  TableSortState,
} from "./types";

export type SortComparable = string | number | boolean | null | undefined;
export type FilterComparable = SortComparable | Date | readonly string[];

/** Normalize select filters to a unique values list (supports legacy ``value``). */
export function selectFilterValues(
  filter: Extract<TableColumnFilter, { type: "select" }>,
): string[] {
  const fromValues = Array.isArray(filter.values) ? filter.values : [];
  const legacy = typeof filter.value === "string" && filter.value ? [filter.value] : [];
  const merged = [...fromValues, ...legacy].map((v) => String(v)).filter((v) => v.length > 0);
  return [...new Set(merged)];
}

function isPinned(col: TableColumnDef): boolean {
  return col.pinned === "last";
}

export function hasFilterableTypedColumns(columns: TableColumnDef[]): boolean {
  return columns.some(
    (col) =>
      !isPinned(col) &&
      col.filterable !== false &&
      (col.dataType !== undefined || col.filterOptions !== undefined || col.filterable === true),
  );
}

/** Non-pinned filterable columns in prefs order (for the filter popover). */
export function resolveFilterableColumns(
  columns: TableColumnDef[],
  prefs: Pick<TablePrefsState, "columnOrder">,
): TableColumnDef[] {
  const byId = new Map(columns.map((c) => [c.id, c]));
  const out: TableColumnDef[] = [];
  for (const id of prefs.columnOrder) {
    const col = byId.get(id);
    if (col && !isPinned(col) && col.filterable !== false) out.push(col);
  }
  return out;
}

export function isFilterActive(filter: TableColumnFilter | undefined): boolean {
  if (!filter) return false;
  switch (filter.type) {
    case "text":
      return filter.value.trim().length > 0;
    case "select":
      return selectFilterValues(filter).length > 0;
    case "boolean":
      return filter.value === "true" || filter.value === "false";
    case "date":
      return Boolean(filter.from?.trim() || filter.to?.trim());
    case "number":
      return Boolean(filter.min?.trim() || filter.max?.trim());
    default:
      return false;
  }
}

export function countActiveFilters(filters: TableColumnFilterMap): number {
  let count = 0;
  for (const filter of Object.values(filters)) {
    if (isFilterActive(filter)) count += 1;
  }
  return count;
}

function normalizeDateKey(raw: FilterComparable): string | null {
  if (raw instanceof Date) {
    if (Number.isNaN(raw.getTime())) return null;
    return raw.toISOString().slice(0, 10);
  }
  if (typeof raw !== "string") return null;
  const match = /^(\d{4}-\d{2}-\d{2})/.exec(raw.trim());
  return match ? match[1]! : null;
}

function normalizeFiniteNumber(raw: FilterComparable): number | null {
  if (typeof raw === "number") return Number.isFinite(raw) ? raw : null;
  if (typeof raw === "string") {
    const trimmed = raw.trim();
    if (!trimmed) return null;
    const parsed = Number(trimmed);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

/** Evaluate whether a single extracted cell value matches an active column filter. */
export function matchesColumnFilter(
  raw: FilterComparable,
  filter: TableColumnFilter,
): boolean {
  if (!isFilterActive(filter)) return true;

  switch (filter.type) {
    case "text": {
      const needle = filter.value.trim().toLowerCase();
      if (!needle) return true;
      if (raw == null) return false;
      const haystack =
        raw instanceof Date ? raw.toISOString().toLowerCase() : String(raw).toLowerCase();
      return haystack.includes(needle);
    }
    case "select": {
      const selected = selectFilterValues(filter);
      if (selected.length === 0) return true;
      if (raw == null) return false;
      if (Array.isArray(raw)) {
        return raw.some((entry) => selected.includes(String(entry)));
      }
      return selected.includes(String(raw));
    }
    case "boolean": {
      if (raw == null) return false;
      const boolVal =
        typeof raw === "boolean"
          ? raw
          : String(raw).toLowerCase() === "true"
            ? true
            : String(raw).toLowerCase() === "false"
              ? false
              : null;
      if (boolVal === null) return false;
      return String(boolVal) === filter.value;
    }
    case "date": {
      const from = filter.from?.trim() || "";
      const to = filter.to?.trim() || "";
      if (!from && !to) return true;
      const dateKey = normalizeDateKey(raw);
      if (!dateKey) return false;
      if (from && dateKey < from) return false;
      if (to && dateKey > to) return false;
      return true;
    }
    case "number": {
      const minRaw = filter.min?.trim() || "";
      const maxRaw = filter.max?.trim() || "";
      const minVal = minRaw ? Number(minRaw) : null;
      const maxVal = maxRaw ? Number(maxRaw) : null;
      const hasMin = minVal !== null && Number.isFinite(minVal);
      const hasMax = maxVal !== null && Number.isFinite(maxVal);
      if (!hasMin && !hasMax) return true;
      const num = normalizeFiniteNumber(raw);
      if (num === null) return false;
      if (hasMin && num < minVal!) return false;
      if (hasMax && num > maxVal!) return false;
      return true;
    }
  }
}

/** Filter rows using active typed column filters (preserves relative row order). */
export function filterRowsByPrefs<T>(
  rows: readonly T[],
  filters: TableColumnFilterMap,
  getValue: (row: T, columnId: string) => FilterComparable,
): T[] {
  const activeEntries = Object.entries(filters).filter(([, f]) => isFilterActive(f));
  if (activeEntries.length === 0) return [...rows];
  return rows.filter((row) =>
    activeEntries.every(([columnId, filter]) => matchesColumnFilter(getValue(row, columnId), filter)),
  );
}

/** Locale-aware row sort using current prefs.sort. Stable when sort is null. */
export function sortRowsByPrefs<T>(
  rows: readonly T[],
  sort: TableSortState | null,
  getValue: (row: T, columnId: string) => SortComparable,
  collator?: Intl.Collator,
): T[] {
  if (!sort) return [...rows];
  const cmp =
    collator ??
    new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
  const dir = sort.direction === "asc" ? 1 : -1;
  const indexed = rows.map((row, index) => ({ row, index }));
  indexed.sort((a, b) => {
    const av = getValue(a.row, sort.columnId);
    const bv = getValue(b.row, sort.columnId);
    let result = 0;
    if (av == null && bv == null) result = 0;
    else if (av == null) result = 1;
    else if (bv == null) result = -1;
    else if (typeof av === "number" && typeof bv === "number") result = av - bv;
    else if (typeof av === "boolean" && typeof bv === "boolean") {
      result = Number(av) - Number(bv);
    } else {
      result = cmp.compare(String(av), String(bv));
    }
    if (result !== 0) return result * dir;
    return a.index - b.index;
  });
  return indexed.map((x) => x.row);
}
