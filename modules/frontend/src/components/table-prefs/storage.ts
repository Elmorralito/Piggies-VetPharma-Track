import {
  clampTablePageSize,
  DEFAULT_TABLE_PAGE_SIZE,
  type TablePrefsState,
  type TableSortState,
} from "./types";

/** Storage key: `vp.tablePrefs.<tableId>` or `vp.tablePrefs.u.<userId>.<tableId>`. */
export function tablePrefsStorageKey(tableId: string, userId?: string | null): string {
  const id = tableId.trim();
  const uid = userId?.trim();
  return uid ? `vp.tablePrefs.u.${uid}.${id}` : `vp.tablePrefs.${id}`;
}

function isSortState(value: unknown): value is TableSortState {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.columnId === "string" &&
    (v.direction === "asc" || v.direction === "desc")
  );
}

export function parseTablePrefs(raw: string | null): TablePrefsState | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object") return null;
    const o = parsed as Record<string, unknown>;
    if (!Array.isArray(o.columnOrder) || !o.columnOrder.every((x) => typeof x === "string")) {
      return null;
    }
    if (
      !Array.isArray(o.hiddenColumnIds) ||
      !o.hiddenColumnIds.every((x) => typeof x === "string")
    ) {
      return null;
    }
    const sort = o.sort === null ? null : isSortState(o.sort) ? o.sort : null;
    if (o.sort !== null && o.sort !== undefined && sort === null) return null;
    const pageSize =
      o.pageSize === undefined || o.pageSize === null
        ? DEFAULT_TABLE_PAGE_SIZE
        : clampTablePageSize(o.pageSize);
    return {
      columnOrder: o.columnOrder as string[],
      hiddenColumnIds: o.hiddenColumnIds as string[],
      sort,
      pageSize,
    };
  } catch {
    return null;
  }
}

export function readTablePrefs(key: string): TablePrefsState | null {
  if (typeof window === "undefined") return null;
  try {
    return parseTablePrefs(window.localStorage.getItem(key));
  } catch {
    return null;
  }
}

export function writeTablePrefs(key: string, prefs: TablePrefsState): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(key, JSON.stringify(prefs));
  } catch {
    /* quota / private mode — ignore */
  }
}

export function clearTablePrefs(key: string): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(key);
  } catch {
    /* ignore */
  }
}
