export type TableFilterType = "text" | "select" | "date" | "number" | "boolean";

export type TableFilterOption = {
  value: string;
  label: string;
};

export type TableColumnFilter =
  | { type: "text"; value: string }
  /** Multi-select via ``values``. Legacy single ``value`` is still accepted when reading. */
  | { type: "select"; values?: string[]; value?: string }
  | { type: "date"; from?: string; to?: string }
  | { type: "number"; min?: string; max?: string }
  | { type: "boolean"; value: "true" | "false" };

export type TableColumnFilterMap = Record<string, TableColumnFilter>;

/** Column definition for a platform table that adopts table-prefs. */
export type TableColumnDef = {
  id: string;
  label: string;
  /** Defaults to true. */
  defaultVisible?: boolean;
  /** Lower first. Defaults to array index when omitted. */
  defaultOrder?: number;
  /**
   * @deprecated Ignored — every non-pinned column is sortable.
   * Pinned-last action columns stay outside the sort UI.
   */
  sortable?: boolean;
  /**
   * Always visible and pinned last (e.g. row actions).
   * Excluded from visibility toggles and reorder controls.
   */
  pinned?: "last";
  /** Column data type powering typed column filters in `PrefsTablePanel` / `TableFilterControl`. */
  dataType?: TableFilterType;
  /** Explicit options when `dataType === "select"`. */
  filterOptions?: readonly TableFilterOption[];
  /** Exclude a non-pinned column from filtering when `false`. Defaults to `true` when filtering is enabled. */
  filterable?: boolean;
};

export type TableSortDirection = "asc" | "desc";

export type TableSortState = {
  columnId: string;
  direction: TableSortDirection;
};

/** Allowed row counts for any platform table that adopts table-prefs. */
export const TABLE_PAGE_SIZE_OPTIONS = [10, 25, 50, 100] as const;
export type TablePageSize = (typeof TABLE_PAGE_SIZE_OPTIONS)[number];
export const DEFAULT_TABLE_PAGE_SIZE: TablePageSize = 25;

export function clampTablePageSize(value: unknown): TablePageSize {
  const n = typeof value === "number" ? value : Number(value);
  if ((TABLE_PAGE_SIZE_OPTIONS as readonly number[]).includes(n)) {
    return n as TablePageSize;
  }
  return DEFAULT_TABLE_PAGE_SIZE;
}

/** Persisted preference blob (localStorage). */
export type TablePrefsState = {
  /** Non-pinned column ids in display order. */
  columnOrder: string[];
  /** Non-pinned column ids the user hid. */
  hiddenColumnIds: string[];
  sort: TableSortState | null;
  /** Rows shown per page (client or server list pages). */
  pageSize: TablePageSize;
};

export type TablePrefsLabels = {
  organizeAria: string;
  panelTitle: string;
  columnsHeading: string;
  /** e.g. "Sort by {column}" when the column is unsorted. */
  sortColumnNone: string;
  /** e.g. "{column}, sorted ascending. Activate to sort descending" */
  sortColumnAsc: string;
  /** e.g. "{column}, sorted descending. Activate to clear sort" */
  sortColumnDesc: string;
  pageSizeHeading: string;
  pageSizeLabel: string;
  moveUp: string;
  moveDown: string;
  reset: string;
  close: string;
  filterAria: string;
  filterPanelTitle: string;
  filterAll: string;
  filterContainsPlaceholder: string;
  filterFrom: string;
  filterTo: string;
  filterMin: string;
  filterMax: string;
  filterYes: string;
  filterNo: string;
  filterClearColumn: string;
  filterClearAll: string;
  filterActiveCount: string;
  filterEmptyResult: string;
};

export type TablePaginationLabels = {
  previous: string;
  next: string;
  /** Landmark label for the pager controls. */
  navAria: string;
  /** e.g. "Showing {from}–{to} of {total}" */
  status: string;
  /** e.g. "Page {page} of {pages}" */
  pageOf: string;
  /** Cursor pages with more available: "Showing {count} on this page" */
  statusPage: string;
  /** Complete single page / no further pages: "Showing {count}" */
  statusCount: string;
};
