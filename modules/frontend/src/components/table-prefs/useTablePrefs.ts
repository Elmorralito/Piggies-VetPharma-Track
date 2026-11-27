"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import {
  countActiveFilters,
  defaultsFromColumns,
  filterRowsByPrefs,
  hasFilterableTypedColumns,
  isFilterActive,
  nextSortState,
  normalizePrefs,
  resolveFilterableColumns,
  resolveFlexibleColumns,
  resolveVisibleColumns,
  sortRowsByPrefs,
  type FilterComparable,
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
  type TableColumnFilter,
  type TableColumnFilterMap,
  type TablePageSize,
  type TablePrefsState,
  type TableSortState,
} from "./types";

export type UseTablePrefsOptions = {
  /** When set, prefs are scoped per user in localStorage. */
  userId?: string | null;
  /** Enable the typed column filter control even if columns do not set `dataType`. */
  enableFilters?: boolean;
};

export type UseTablePrefsResult = {
  tableId: string;
  storageKey: string;
  prefs: TablePrefsState;
  /** Columns to render (ordered, pinned last). */
  visibleColumns: TableColumnDef[];
  /** Non-pinned columns in prefs order (panel). */
  flexibleColumns: TableColumnDef[];
  /** Non-pinned filterable columns in prefs order (filter popover). */
  filterableColumns: TableColumnDef[];
  /** True when the table declares typed filter columns or opts in via `enableFilters`. */
  hasFilters: boolean;
  filters: TableColumnFilterMap;
  activeFilterCount: number;
  setFilter: (columnId: string, filter: TableColumnFilter | null) => void;
  clearFilter: (columnId: string) => void;
  clearFilters: () => void;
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
  filterRows: <T>(
    rows: readonly T[],
    getValue: (row: T, columnId: string) => FilterComparable,
  ) => T[];
  sortRows: <T>(
    rows: readonly T[],
    getValue: (row: T, columnId: string) => SortComparable,
  ) => T[];
  filterAndSortRows: <T>(
    rows: readonly T[],
    getSortValue: (row: T, columnId: string) => SortComparable,
    getFilterValue?: (row: T, columnId: string) => FilterComparable,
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
  const [filters, setFilters] = useState<TableColumnFilterMap>({});
  const [hydrated, setHydrated] = useState(false);

  // Re-normalize when column defs change (new labels/ids).
  const columnSignature = columns
    .map(
      (c) =>
        `${c.id}:${c.defaultVisible !== false}:${c.pinned ?? ""}:${c.sortable !== false}:${c.dataType ?? ""}:${c.filterable !== false}`,
    )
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
  const filterableColumns = useMemo(
    () => resolveFilterableColumns(columns, prefs),
    [columns, prefs],
  );
  const hasFilters = useMemo(
    () =>
      (Boolean(options?.enableFilters) || hasFilterableTypedColumns(columns)) &&
      filterableColumns.length > 0,
    [columns, filterableColumns.length, options?.enableFilters],
  );
  const activeFilterCount = useMemo(() => countActiveFilters(filters), [filters]);

  const setFilter = useCallback(
    (columnId: string, filter: TableColumnFilter | null) => {
      setFilters((prev) => {
        const next = { ...prev };
        if (!filter || !isFilterActive(filter)) {
          delete next[columnId];
        } else {
          next[columnId] = filter;
        }
        return next;
      });
    },
    [],
  );

  const clearFilter = useCallback((columnId: string) => {
    setFilters((prev) => {
      if (!(columnId in prev)) return prev;
      const next = { ...prev };
      delete next[columnId];
      return next;
    });
  }, []);

  const clearFilters = useCallback(() => {
    setFilters((prev) => (Object.keys(prev).length === 0 ? prev : {}));
  }, []);

  const setSort = useCallback(
    (sort: TableSortState | null) => {
      persist((prev) => ({ ...prev, sort }));
    },
    [persist],
  );

  const cycleSort = useCallback(
    (columnId: string) => {
      const col = columns.find((c) => c.id === columnId);
      if (!col || col.pinned === "last") return;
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
    setFilters({});
    persist(() => defaultsFromColumns(columns));
  }, [columns, persist, storageKey]);

  const filterRows = useCallback(
    <T,>(
      rows: readonly T[],
      getValue: (row: T, columnId: string) => FilterComparable,
    ) => filterRowsByPrefs(rows, filters, getValue),
    [filters],
  );

  const sortRows = useCallback(
    <T,>(
      rows: readonly T[],
      getValue: (row: T, columnId: string) => SortComparable,
    ) => sortRowsByPrefs(rows, prefs.sort, getValue),
    [prefs.sort],
  );

  const filterAndSortRows = useCallback(
    <T,>(
      rows: readonly T[],
      getSortValue: (row: T, columnId: string) => SortComparable,
      getFilterValue?: (row: T, columnId: string) => FilterComparable,
    ) =>
      sortRowsByPrefs(
        filterRowsByPrefs(rows, filters, getFilterValue ?? getSortValue),
        prefs.sort,
        getSortValue,
      ),
    [filters, prefs.sort],
  );

  return useMemo(
    () => ({
      tableId,
      storageKey,
      prefs,
      visibleColumns,
      flexibleColumns,
      filterableColumns,
      hasFilters,
      filters,
      activeFilterCount,
      setFilter,
      clearFilter,
      clearFilters,
      sort: prefs.sort,
      setSort,
      cycleSort,
      pageSize: prefs.pageSize,
      setPageSize,
      isColumnVisible,
      setColumnVisible,
      moveColumn,
      reset,
      filterRows,
      sortRows,
      filterAndSortRows,
    }),
    [
      activeFilterCount,
      clearFilter,
      clearFilters,
      cycleSort,
      filterAndSortRows,
      filterRows,
      filterableColumns,
      filters,
      flexibleColumns,
      hasFilters,
      isColumnVisible,
      moveColumn,
      prefs,
      reset,
      setColumnVisible,
      setFilter,
      setPageSize,
      setSort,
      sortRows,
      storageKey,
      tableId,
      visibleColumns,
    ],
  );
}
