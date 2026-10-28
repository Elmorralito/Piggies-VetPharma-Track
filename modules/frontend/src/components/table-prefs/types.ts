/** Column definition for a platform table that adopts table-prefs. */
export type TableColumnDef = {
  id: string;
  label: string;
  /** Defaults to true. */
  defaultVisible?: boolean;
  /** Lower first. Defaults to array index when omitted. */
  defaultOrder?: number;
  /** Defaults to true. Pinned columns are never sortable via prefs. */
  sortable?: boolean;
  /**
   * Always visible and pinned last (e.g. row actions).
   * Excluded from visibility toggles and reorder controls.
   */
  pinned?: "last";
};

export type TableSortDirection = "asc" | "desc";

export type TableSortState = {
  columnId: string;
  direction: TableSortDirection;
};

/** Persisted preference blob (localStorage). */
export type TablePrefsState = {
  /** Non-pinned column ids in display order. */
  columnOrder: string[];
  /** Non-pinned column ids the user hid. */
  hiddenColumnIds: string[];
  sort: TableSortState | null;
};

export type TablePrefsLabels = {
  organizeAria: string;
  panelTitle: string;
  columnsHeading: string;
  sortHeading: string;
  sortBy: string;
  sortNone: string;
  sortAsc: string;
  sortDesc: string;
  moveUp: string;
  moveDown: string;
  reset: string;
  close: string;
};
