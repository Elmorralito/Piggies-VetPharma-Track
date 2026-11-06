"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import {
  defaultsFromColumns,
  nextSortState,
  normalizePrefs,
  resolveFlexibleColumns,
  resolveVisibleColumns,
  sortRowsByPrefs,
  type SortComparable,
} from "./applyPrefs";
import {
  clearTablePrefs,
  readTablePrefs,
  tablePrefsStorageKey,
  writeTablePrefs,
} from "./storage";
import {
  clampTablePageSize,
  type TableColumnDef,
  type TablePageSize,
  type TablePrefsState,
  type TableSortState,
} from "./types";

export type UseTablePrefsOptions = {
  /** When set, prefs are scoped per user in localStorage. */
  userId?: string | null;
};

export type UseTablePrefsResult = {
  tableId: string;
  storageKey: string;
  prefs: TablePrefsState;
  /** Columns to render (ordered, pinned last). */
  visibleColumns: TableColumnDef[];
  /** Non-pinned columns in prefs order (panel). */
  flexibleColumns: TableColumnDef[];
  sort: TableSortState | null;
  setSort: (sort: TableSortState | null) => void;
  /** Header click: asc → desc → clear. */
  cycleSort: (columnId: string) => void;
  pageSize: TablePageSize;
  setPageSize: (pageSize: TablePageSize) => void;
  isColumnVisible: (columnId: string) => boolean;
  setColumnVisible: (columnId: string, visible: boolean) => void;
  moveColumn: (columnId: string, direction: "up" | "down") => void;
  reset: () => void;
  sortRows: <T>(
    rows: readonly T[],
    getValue: (row: T, columnId: string) => SortComparable,
  ) => T[];
};

/**
 * Persist column visibility/order + row sort for a named table.
 *
 * @example
 * const cols = useMemo(() => [...], [labels]);
 * const prefs = useTablePrefs("catalog.products", cols, { userId: auth?.user_id });
 * const rows = useMemo(() => prefs.sortRows(filtered, getVal), [prefs, filtered]);
 */
export function useTablePrefs(
  tableId: string,
  columns: TableColumnDef[],
  options?: UseTablePrefsOptions,
): UseTablePrefsResult {
  const storageKey = tablePrefsStorageKey(tableId, options?.userId);
  const [prefs, setPrefs] = useState<TablePrefsState>(() =>
    normalizePrefs(columns, null),
  );
  const [hydrated, setHydrated] = useState(false);

  // Re-normalize when column defs change (new labels/ids).
  const columnSignature = columns
    .map((c) => `${c.id}:${c.defaultVisible !== false}:${c.pinned ?? ""}:${c.sortable !== false}`)
    .join("|");

  useEffect(() => {
    const stored = readTablePrefs(storageKey);
    setPrefs(normalizePrefs(columns, stored));
    setHydrated(true);
    // columns identity via signature
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storageKey, columnSignature]);

  const persist = useCallback(
    (updater: (prev: TablePrefsState) => TablePrefsState) => {
      setPrefs((prev) => {
        const next = updater(prev);
        if (hydrated) writeTablePrefs(storageKey, next);
        return next;
      });
    },
    [hydrated, storageKey],
  );

  const visibleColumns = useMemo(
    () => resolveVisibleColumns(columns, prefs),
    [columns, prefs],
  );
  const flexibleColumns = useMemo(
    () => resolveFlexibleColumns(columns, prefs),
    [columns, prefs],
  );

  const setSort = useCallback(
    (sort: TableSortState | null) => {
      persist((prev) => ({ ...prev, sort }));
    },
    [persist],
  );

  const cycleSort = useCallback(
    (columnId: string) => {
      const col = columns.find((c) => c.id === columnId);
      if (!col || col.pinned === "last" || col.sortable === false) return;
      persist((prev) => ({ ...prev, sort: nextSortState(prev.sort, columnId) }));
    },
    [columns, persist],
  );

  const setPageSize = useCallback(
    (pageSize: TablePageSize) => {
      persist((prev) => ({ ...prev, pageSize: clampTablePageSize(pageSize) }));
    },
    [persist],
  );

  const isColumnVisible = useCallback(
    (columnId: string) => !prefs.hiddenColumnIds.includes(columnId),
    [prefs.hiddenColumnIds],
  );

  const setColumnVisible = useCallback(
    (columnId: string, visible: boolean) => {
      const col = columns.find((c) => c.id === columnId);
      if (!col || col.pinned === "last") return;
      persist((prev) => {
        const hidden = new Set(prev.hiddenColumnIds);
        if (visible) hidden.delete(columnId);
        else hidden.add(columnId);
        const visibleCount = prev.columnOrder.filter((id) => !hidden.has(id)).length;
        if (!visible && visibleCount === 0) return prev;
        return { ...prev, hiddenColumnIds: [...hidden] };
      });
    },
    [columns, persist],
  );

  const moveColumn = useCallback(
    (columnId: string, direction: "up" | "down") => {
      persist((prev) => {
        const order = [...prev.columnOrder];
        const index = order.indexOf(columnId);
        if (index < 0) return prev;
        const target = direction === "up" ? index - 1 : index + 1;
        if (target < 0 || target >= order.length) return prev;
        const tmp = order[index]!;
        order[index] = order[target]!;
        order[target] = tmp;
        return { ...prev, columnOrder: order };
      });
    },
    [persist],
  );

  const reset = useCallback(() => {
    clearTablePrefs(storageKey);
    persist(() => defaultsFromColumns(columns));
  }, [columns, persist, storageKey]);

  const sortRows = useCallback(
    <T,>(
      rows: readonly T[],
      getValue: (row: T, columnId: string) => SortComparable,
    ) => sortRowsByPrefs(rows, prefs.sort, getValue),
    [prefs.sort],
  );

  return {
    tableId,
    storageKey,
    prefs,
    visibleColumns,
    flexibleColumns,
    sort: prefs.sort,
    setSort,
    cycleSort,
    pageSize: prefs.pageSize,
    setPageSize,
    isColumnVisible,
    setColumnVisible,
    moveColumn,
    reset,
    sortRows,
  };
}
