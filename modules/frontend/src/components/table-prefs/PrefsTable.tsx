"use client";

import type { ComponentProps, ReactNode } from "react";

import { useMessages } from "@/i18n/LocaleProvider";

import { TableFilterControl } from "./TableFilterControl";
import { TablePagination } from "./TablePagination";
import { TablePrefsControl, TableSortHeader } from "./TablePrefsControl";
import { TableRefreshButton } from "./TableRefreshButton";
import type { TableColumnDef, TablePaginationLabels, TablePrefsLabels } from "./types";
import type { UseTablePrefsResult } from "./useTablePrefs";

type OffsetPagination = {
  mode?: "offset";
  labels: TablePaginationLabels;
  pageIndex: number;
  pageCount: number;
  total: number;
  pageSize: number;
  onPageChange: (pageIndex: number) => void;
};

type CursorPagination = {
  mode: "cursor";
  labels: TablePaginationLabels;
  count: number;
  hasPrevious: boolean;
  hasNext: boolean;
  onPrevious: () => void;
  onNext: () => void;
};

export type PrefsTablePagination = OffsetPagination | CursorPagination;

export type PrefsTablePanelProps = {
  title: string;
  description?: string;
  /** Extra controls to the left of refresh/prefs (filters, etc.). */
  toolbarStart?: ReactNode;
  refresh?: {
    label: string;
    busyLabel?: string;
    busy?: boolean;
    onClick: () => void;
    disabled?: boolean;
  };
  prefs: UseTablePrefsResult;
  prefsLabels: TablePrefsLabels;
  /** When false, hide the gear even if rows exist. Default: show when ``showPrefs`` is true. */
  showPrefs?: boolean;
  /** Show typed column filter popover alongside the gear. Defaults to `showPrefs && prefs.hasFilters`. */
  showFilters?: boolean;
  children: ReactNode;
  className?: string;
  "aria-label"?: string;
  "aria-busy"?: boolean | undefined;
};

/** Standard list panel chrome: title, optional hint, refresh + filter + prefs gear. */
export function PrefsTablePanel({
  title,
  description,
  toolbarStart,
  refresh,
  prefs,
  prefsLabels,
  showPrefs = true,
  showFilters,
  children,
  className,
  "aria-label": ariaLabel,
  "aria-busy": ariaBusy,
}: PrefsTablePanelProps) {
  const filtersVisible = (showFilters ?? showPrefs) && prefs.hasFilters;
  return (
    <section
      className={`vp-panel vp-prefs-panel space-y-4 ${className ?? ""}`.trim()}
      aria-label={ariaLabel}
      aria-busy={ariaBusy}
    >
      <div className="vp-prefs-panel__head flex flex-wrap items-baseline justify-between gap-3">
        <div className={`min-w-0 ${description ? "space-y-1" : ""}`}>
          <p className="vp-prefs-panel__title font-semibold tracking-tight text-balance">{title}</p>
          {description ? (
            <p className="text-sm text-ink-muted leading-relaxed max-w-2xl">{description}</p>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {toolbarStart}
          {refresh ? (
            <TableRefreshButton
              label={refresh.label}
              busyLabel={refresh.busyLabel}
              busy={refresh.busy}
              disabled={refresh.disabled}
              onClick={refresh.onClick}
            />
          ) : null}
          {filtersVisible || showPrefs ? (
            <div className="inline-flex items-center gap-2 shrink-0">
              {filtersVisible ? <TableFilterControl prefs={prefs} labels={prefsLabels} /> : null}
              {showPrefs ? <TablePrefsControl prefs={prefs} labels={prefsLabels} /> : null}
            </div>
          ) : null}
        </div>
      </div>
      {children}
    </section>
  );
}

export type PrefsTableProps<T> = {
  prefs: UseTablePrefsResult;
  rows: T[];
  getRowKey: (row: T) => string;
  /** Default cell renderer; used when ``renderBody`` is omitted. */
  renderCell: (column: TableColumnDef, row: T) => ReactNode;
  getRowClassName?: (row: T) => string | undefined;
  /** Extra row attributes (selection, keyboard, chart focus) merged onto the standard row. */
  bindRow?: (row: T) => Omit<ComponentProps<"tr">, "key" | "children" | "className">;
  /** Escape hatch for multi-row bodies (inline editors, nested fragments). */
  renderBody?: (ctx: {
    columns: TableColumnDef[];
    rows: T[];
    renderCell: (column: TableColumnDef, row: T) => ReactNode;
  }) => ReactNode;
  empty?: ReactNode;
  loading?: boolean;
  loadingLabel?: ReactNode;
  /** Shown above the table (errors, notices). */
  before?: ReactNode;
  /** Optional `<tfoot>` content aligned to the visible columns. */
  renderFooter?: (ctx: { columns: TableColumnDef[]; rows: T[] }) => ReactNode;
  /** Extra class on the horizontal scroll wrapper. */
  scrollClassName?: string;
  tableClassName?: string;
  pagination?: PrefsTablePagination | null;
  /** Extra class on ``<th>``; pinned-last defaults to ``text-right``. */
  headerClassName?: (column: TableColumnDef) => string | undefined;
  cellClassName?: (column: TableColumnDef, row: T) => string | undefined;
};

/**
 * Shared prefs-aware data table: sort headers, visible columns, empty/loading,
 * and offset or cursor pagination. Pair with ``PrefsTablePanel`` for chrome.
 */
export function PrefsTable<T>({
  prefs,
  rows,
  getRowKey,
  renderCell,
  getRowClassName,
  bindRow,
  renderBody,
  empty,
  loading = false,
  loadingLabel,
  before,
  renderFooter,
  scrollClassName,
  tableClassName,
  pagination = null,
  headerClassName,
  cellClassName,
}: PrefsTableProps<T>) {
  const columns = prefs.visibleColumns;
  const sortLabels = useMessages().tablePrefs;

  return (
    <>
      {before}
      {loading && rows.length === 0 && loadingLabel ? loadingLabel : null}
      {!loading && rows.length === 0 ? (
        prefs.activeFilterCount > 0 ? (
          <div className="flex flex-wrap items-center gap-3 text-sm text-ink-muted">
            <p className="text-pretty leading-relaxed">{sortLabels.filterEmptyResult}</p>
            <button
              type="button"
              className="border border-line/80 bg-surface-raised/70 px-2.5 py-1 text-xs font-medium text-ink hover:bg-teal-soft/70"
              onClick={() => prefs.clearFilters()}
            >
              {sortLabels.filterClearAll}
            </button>
          </div>
        ) : (
          (empty ?? null)
        )
      ) : null}
      {rows.length > 0 ? (
        <>
          <div className={`vp-prefs-scroll overflow-x-auto ${scrollClassName ?? ""}`.trim()}>
            <table
              className={`vp-prefs-table w-full text-sm vp-list [content-visibility:auto] ${tableClassName ?? ""}`.trim()}
            >
              <thead className="vp-prefs-thead text-left">
                <tr>
                  {columns.map((col) => {
                    const pinnedLast = col.pinned === "last";
                    const extra = headerClassName?.(col);
                    const sorted =
                      !pinnedLast && prefs.sort?.columnId === col.id ? prefs.sort.direction : null;
                    const ariaSort =
                      pinnedLast || !sorted
                        ? pinnedLast
                          ? undefined
                          : ("none" as const)
                        : sorted === "asc"
                          ? ("ascending" as const)
                          : ("descending" as const);
                    return (
                      <th
                        key={col.id}
                        scope="col"
                        aria-sort={ariaSort}
                        className={`vp-prefs-th ${pinnedLast ? "text-right" : ""} ${extra ?? ""}`.trim()}
                        data-sortable={pinnedLast ? undefined : "true"}
                        data-sorted={sorted ?? undefined}
                      >
                        {pinnedLast ? (
                          <span className="sr-only">{col.label || undefined}</span>
                        ) : (
                          <TableSortHeader
                            label={col.label}
                            columnId={col.id}
                            sort={prefs.sort}
                            sortable
                            onCycle={prefs.cycleSort}
                            labels={sortLabels}
                          />
                        )}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              {renderBody ? (
                <tbody className="vp-prefs-tbody">{renderBody({ columns, rows, renderCell })}</tbody>
              ) : (
                <tbody className="vp-prefs-tbody">
                    {rows.map((row) => (
                    <tr
                      key={getRowKey(row)}
                      {...(bindRow?.(row) ?? {})}
                      className={`vp-prefs-row align-top ${getRowClassName?.(row) ?? ""}`.trim()}
                    >
                      {columns.map((col) => (
                        <td
                          key={col.id}
                          className={`vp-prefs-td ${cellClassName?.(col, row) ?? ""}`.trim()}
                        >
                          {renderCell(col, row)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              )}
              {renderFooter ? (
                <tfoot className="vp-prefs-tfoot">{renderFooter({ columns, rows })}</tfoot>
              ) : null}
            </table>
          </div>
          {pagination ? (
            pagination.mode === "cursor" ? (
              <TablePagination
                mode="cursor"
                labels={pagination.labels}
                count={pagination.count}
                hasPrevious={pagination.hasPrevious}
                hasNext={pagination.hasNext}
                onPrevious={pagination.onPrevious}
                onNext={pagination.onNext}
              />
            ) : (
              <TablePagination
                labels={pagination.labels}
                pageIndex={pagination.pageIndex}
                pageCount={pagination.pageCount}
                total={pagination.total}
                pageSize={pagination.pageSize}
                onPageChange={pagination.onPageChange}
              />
            )
          ) : null}
        </>
      ) : null}
    </>
  );
}
