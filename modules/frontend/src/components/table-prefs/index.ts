/**
 * Reusable table organize/configure prefs (column visibility, order, row sort).
 *
 * Adoption sketch:
 * ```tsx
 * const columns = useMemo<TableColumnDef[]>(() => [
 *   { id: "code", label: t.code },
 *   { id: "name", label: t.name },
 *   { id: "actions", label: "", pinned: "last", sortable: false },
 * ], [t]);
 * const prefs = useTablePrefs("module.tableKey", columns, { userId: auth.user_id });
 * const rows = useMemo(() => prefs.sortRows(data, (row, id) => ...), [prefs, data]);
 * // render gear: <TablePrefsControl prefs={prefs} labels={messages.tablePrefs} />
 * // render thead from prefs.visibleColumns + TableSortHeader
 * ```
 *
 * Storage: `vp.tablePrefs.<tableId>` or `vp.tablePrefs.u.<userId>.<tableId>`.
 * See README.md in this folder.
 */
export type {
  TableColumnDef,
  TablePrefsLabels,
  TablePrefsState,
  TableSortDirection,
  TableSortState,
} from "./types";
export {
  defaultsFromColumns,
  nextSortState,
  normalizePrefs,
  resolveFlexibleColumns,
  resolveVisibleColumns,
  sortRowsByPrefs,
} from "./applyPrefs";
export { tablePrefsStorageKey } from "./storage";
export { useTablePrefs } from "./useTablePrefs";
export type { UseTablePrefsOptions, UseTablePrefsResult } from "./useTablePrefs";
export { TablePrefsControl, TableSortHeader } from "./TablePrefsControl";
