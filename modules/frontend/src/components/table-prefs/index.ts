/**
 * Reusable table organize/configure prefs (columns, sort, rows-per-page).
 *
 * Adoption sketch:
 * ```tsx
 * const columns = useMemo<TableColumnDef[]>(() => [
 *   { id: "code", label: t.code },
 *   { id: "name", label: t.name },
 *   { id: "actions", label: "", pinned: "last", sortable: false },
 * ], [t]);
 * const prefs = useTablePrefs("module.tableKey", columns, { userId: auth.user_id });
 * const sorted = useMemo(() => prefs.sortRows(data, (row, id) => ...), [prefs, data]);
 * const paging = useMemo(
 *   () => pageRows(sorted, pageIndex, prefs.pageSize),
 *   [sorted, pageIndex, prefs.pageSize],
 * );
 * // shell: <PrefsTablePanel title={…} prefs={prefs} prefsLabels={…} refresh={…}>
 * // table: <PrefsTable prefs={prefs} rows={paging.pageRows} renderCell={…} pagination={…} />
 * // gear: <TablePrefsControl prefs={prefs} labels={messages.tablePrefs} />
 * // refresh: <TableRefreshButton label={…} onClick={…} />
 * // pager: <TablePagination ... labels={messages.tablePagination} />
 * ```
 *
 * Storage: `vp.tablePrefs.<tableId>` or `vp.tablePrefs.u.<userId>.<tableId>`.
 * See README.md in this folder.
 */
export type {
  TableColumnDef,
  TablePageSize,
  TablePaginationLabels,
  TablePrefsLabels,
  TablePrefsState,
  TableSortDirection,
  TableSortState,
} from "./types";
export {
  DEFAULT_TABLE_PAGE_SIZE,
  TABLE_PAGE_SIZE_OPTIONS,
  clampTablePageSize,
} from "./types";
export {
  defaultsFromColumns,
  nextSortState,
  normalizePrefs,
  pageRows,
  resolveFlexibleColumns,
  resolveVisibleColumns,
  sortRowsByPrefs,
} from "./applyPrefs";
export { tablePrefsStorageKey } from "./storage";
export { useTablePrefs } from "./useTablePrefs";
export type { UseTablePrefsOptions, UseTablePrefsResult } from "./useTablePrefs";
export { usePagedList } from "./usePagedList";
export { TablePrefsControl, TableSortHeader } from "./TablePrefsControl";
export { TableRefreshButton } from "./TableRefreshButton";
export { TablePagination } from "./TablePagination";
export { PrefsTable, PrefsTablePanel } from "./PrefsTable";
export type { PrefsTablePagination, PrefsTablePanelProps, PrefsTableProps } from "./PrefsTable";
