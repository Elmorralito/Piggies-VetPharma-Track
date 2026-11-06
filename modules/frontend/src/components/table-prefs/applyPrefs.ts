import {
  clampTablePageSize,
  DEFAULT_TABLE_PAGE_SIZE,
  type TableColumnDef,
  type TablePrefsState,
  type TableSortState,
} from "./types";

function isPinned(col: TableColumnDef): boolean {
  return col.pinned === "last";
}

function defaultOrderIndex(columns: TableColumnDef[]): Map<string, number> {
  const map = new Map<string, number>();
  columns.forEach((col, index) => {
    map.set(col.id, col.defaultOrder ?? index);
  });
  return map;
}

/** Build defaults from column defs (ignores any stored prefs). */
export function defaultsFromColumns(columns: TableColumnDef[]): TablePrefsState {
  const orderMap = defaultOrderIndex(columns);
  const flexible = columns.filter((c) => !isPinned(c));
  flexible.sort((a, b) => (orderMap.get(a.id) ?? 0) - (orderMap.get(b.id) ?? 0));
  return {
    columnOrder: flexible.map((c) => c.id),
    hiddenColumnIds: flexible.filter((c) => c.defaultVisible === false).map((c) => c.id),
    sort: null,
    pageSize: DEFAULT_TABLE_PAGE_SIZE,
  };
}

/**
 * Merge stored prefs with current column defs (drops unknown ids, appends new ones).
 */
export function normalizePrefs(
  columns: TableColumnDef[],
  stored: TablePrefsState | null,
): TablePrefsState {
  const defaults = defaultsFromColumns(columns);
  if (!stored) return defaults;

  const flexibleIds = new Set(columns.filter((c) => !isPinned(c)).map((c) => c.id));
  const seen = new Set<string>();
  const columnOrder: string[] = [];

  for (const id of stored.columnOrder) {
    if (flexibleIds.has(id) && !seen.has(id)) {
      columnOrder.push(id);
      seen.add(id);
    }
  }
  for (const id of defaults.columnOrder) {
    if (!seen.has(id)) {
      columnOrder.push(id);
      seen.add(id);
    }
  }

  const hiddenColumnIds = stored.hiddenColumnIds.filter((id) => flexibleIds.has(id));

  let sort: TableSortState | null = null;
  if (stored.sort && flexibleIds.has(stored.sort.columnId)) {
    const col = columns.find((c) => c.id === stored.sort!.columnId);
    if (col && col.sortable !== false && !isPinned(col)) {
      sort = stored.sort;
    }
  }

  const pageSize = clampTablePageSize(
    stored.pageSize !== undefined ? stored.pageSize : DEFAULT_TABLE_PAGE_SIZE,
  );

  return { columnOrder, hiddenColumnIds, sort, pageSize };
}

/** Slice sorted/filtered rows for the current 0-based page. */
export function pageRows<T>(
  rows: readonly T[],
  pageIndex: number,
  pageSize: number,
): { pageRows: T[]; pageCount: number; pageIndex: number } {
  const size = Math.max(1, pageSize);
  const pageCount = Math.max(1, Math.ceil(rows.length / size));
  const safeIndex = Math.min(Math.max(0, pageIndex), pageCount - 1);
  const start = safeIndex * size;
  return {
    pageRows: rows.slice(start, start + size),
    pageCount,
    pageIndex: safeIndex,
  };
}

/** Ordered visible columns for `<thead>` / cell render (pinned last). */
export function resolveVisibleColumns(
  columns: TableColumnDef[],
  prefs: TablePrefsState,
): TableColumnDef[] {
  const byId = new Map(columns.map((c) => [c.id, c]));
  const hidden = new Set(prefs.hiddenColumnIds);
  const visible: TableColumnDef[] = [];

  for (const id of prefs.columnOrder) {
    const col = byId.get(id);
    if (!col || isPinned(col) || hidden.has(id)) continue;
    visible.push(col);
  }

  for (const col of columns) {
    if (isPinned(col)) visible.push(col);
  }

  return visible;
}

/** Non-pinned columns in prefs order (for the organize panel). */
export function resolveFlexibleColumns(
  columns: TableColumnDef[],
  prefs: TablePrefsState,
): TableColumnDef[] {
  const byId = new Map(columns.map((c) => [c.id, c]));
  const out: TableColumnDef[] = [];
  for (const id of prefs.columnOrder) {
    const col = byId.get(id);
    if (col && !isPinned(col)) out.push(col);
  }
  return out;
}

export type SortComparable = string | number | boolean | null | undefined;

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

export function nextSortState(
  current: TableSortState | null,
  columnId: string,
): TableSortState | null {
  if (!current || current.columnId !== columnId) {
    return { columnId, direction: "asc" };
  }
  if (current.direction === "asc") {
    return { columnId, direction: "desc" };
  }
  return null;
}
