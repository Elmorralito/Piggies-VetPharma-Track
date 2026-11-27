"use client";

import { useEffect, useId, useRef, useState } from "react";

import { useMessages } from "@/i18n/LocaleProvider";

import type { UseTablePrefsResult } from "./useTablePrefs";
import {
  TABLE_PAGE_SIZE_OPTIONS,
  type TablePageSize,
  type TablePrefsLabels,
  type TableSortState,
} from "./types";

function GearIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <path d="M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z" />
      <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9c.3.6.9 1 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z" />
    </svg>
  );
}

type TablePrefsControlProps = {
  prefs: UseTablePrefsResult;
  labels: TablePrefsLabels;
  className?: string;
};

export function TablePrefsControl({ prefs, labels, className }: TablePrefsControlProps) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const titleId = useId();
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        buttonRef.current?.focus();
      }
    }

    function onPointerDown(event: MouseEvent) {
      const target = event.target as Node | null;
      if (!target) return;
      if (panelRef.current?.contains(target) || buttonRef.current?.contains(target)) return;
      setOpen(false);
    }

    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, [open]);

  useEffect(() => {
    if (open) panelRef.current?.querySelector<HTMLElement>("button, input, select")?.focus();
  }, [open]);

  const sortableOptions = prefs.flexibleColumns;

  function onSortColumnChange(columnId: string) {
    if (!columnId) {
      prefs.setSort(null);
      return;
    }
    const direction = prefs.sort?.direction ?? "asc";
    prefs.setSort({ columnId, direction });
  }

  function onSortDirectionChange(direction: TableSortState["direction"]) {
    if (!prefs.sort) return;
    prefs.setSort({ ...prefs.sort, direction });
  }

  return (
    <div className={`relative inline-flex ${className ?? ""}`}>
      <button
        ref={buttonRef}
        type="button"
        className={`inline-flex h-9 w-9 items-center justify-center rounded-sm border text-ink transition-colors ${
          open
            ? "border-teal bg-teal/10 text-teal-deep"
            : "border-line/80 bg-surface-raised/70 hover:bg-teal-soft/70"
        }`}
        aria-label={labels.organizeAria}
        aria-expanded={open}
        aria-controls={panelId}
        title={labels.organizeAria}
        onClick={() => setOpen((v) => !v)}
      >
        <GearIcon className="h-4 w-4" />
      </button>

      {open ? (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-modal="false"
          aria-labelledby={titleId}
          className="absolute right-0 top-full z-40 mt-1 w-[min(100vw-2rem,20rem)] border border-line/80 bg-surface-raised shadow-md"
        >
          <div className="flex items-start justify-between gap-2 border-b border-line/80 px-3 py-2">
            <p id={titleId} className="text-sm font-medium text-ink">
              {labels.panelTitle}
            </p>
            <button
              type="button"
              className="shrink-0 border border-line/80 px-2 py-0.5 text-xs text-ink-muted hover:bg-teal-soft/70 hover:text-ink"
              onClick={() => {
                setOpen(false);
                buttonRef.current?.focus();
              }}
            >
              {labels.close}
            </button>
          </div>

          <div className="max-h-[min(70vh,24rem)] space-y-4 overflow-y-auto px-3 py-3">
            <section className="space-y-2">
              <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">
                {labels.columnsHeading}
              </p>
              <ul className="space-y-1.5">
                {prefs.flexibleColumns.map((col, index) => {
                  const visible = prefs.isColumnVisible(col.id);
                  return (
                    <li
                      key={col.id}
                      className="flex items-center gap-2 border border-line/60 bg-surface-raised/40 px-2 py-1.5"
                    >
                      <label className="flex min-w-0 flex-1 items-center gap-2 text-sm text-ink">
                        <input
                          type="checkbox"
                          checked={visible}
                          onChange={(event) =>
                            prefs.setColumnVisible(col.id, event.target.checked)
                          }
                        />
                        <span className="truncate">{col.label}</span>
                      </label>
                      <div className="flex shrink-0 gap-1">
                        <button
                          type="button"
                          className="border border-line/80 px-1.5 py-0.5 text-xs text-ink-muted disabled:opacity-40 hover:bg-teal-soft/70"
                          aria-label={`${labels.moveUp}: ${col.label}`}
                          disabled={index === 0}
                          onClick={() => prefs.moveColumn(col.id, "up")}
                        >
                          ↑
                        </button>
                        <button
                          type="button"
                          className="border border-line/80 px-1.5 py-0.5 text-xs text-ink-muted disabled:opacity-40 hover:bg-teal-soft/70"
                          aria-label={`${labels.moveDown}: ${col.label}`}
                          disabled={index === prefs.flexibleColumns.length - 1}
                          onClick={() => prefs.moveColumn(col.id, "down")}
                        >
                          ↓
                        </button>
                      </div>
                    </li>
                  );
                })}
              </ul>
            </section>

            <section className="space-y-2">
              <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">
                {labels.sortHeading}
              </p>
              <label className="block space-y-1 text-sm">
                <span className="text-ink-muted text-xs">{labels.sortBy}</span>
                <select
                  className="w-full border border-line px-2 py-1.5 bg-surface-raised"
                  value={prefs.sort?.columnId ?? ""}
                  onChange={(event) => onSortColumnChange(event.target.value)}
                >
                  <option value="">{labels.sortNone}</option>
                  {sortableOptions.map((col) => (
                    <option key={col.id} value={col.id}>
                      {col.label}
                    </option>
                  ))}
                </select>
              </label>
              <div className="flex gap-2" role="group" aria-label={labels.sortHeading}>
                <button
                  type="button"
                  disabled={!prefs.sort}
                  className={`flex-1 border px-2 py-1.5 text-xs disabled:opacity-40 ${
                    prefs.sort?.direction === "asc"
                      ? "border-teal bg-teal/10 text-teal-deep"
                      : "border-line/80 text-ink-muted hover:bg-teal-soft/70"
                  }`}
                  onClick={() => onSortDirectionChange("asc")}
                >
                  {labels.sortAsc}
                </button>
                <button
                  type="button"
                  disabled={!prefs.sort}
                  className={`flex-1 border px-2 py-1.5 text-xs disabled:opacity-40 ${
                    prefs.sort?.direction === "desc"
                      ? "border-teal bg-teal/10 text-teal-deep"
                      : "border-line/80 text-ink-muted hover:bg-teal-soft/70"
                  }`}
                  onClick={() => onSortDirectionChange("desc")}
                >
                  {labels.sortDesc}
                </button>
              </div>
            </section>

            <section className="space-y-2">
              <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">
                {labels.pageSizeHeading}
              </p>
              <label className="block space-y-1 text-sm">
                <span className="text-ink-muted text-xs">{labels.pageSizeLabel}</span>
                <select
                  className="w-full border border-line px-2 py-1.5 bg-surface-raised"
                  value={prefs.pageSize}
                  onChange={(event) =>
                    prefs.setPageSize(Number(event.target.value) as TablePageSize)
                  }
                >
                  {TABLE_PAGE_SIZE_OPTIONS.map((size) => (
                    <option key={size} value={size}>
                      {size}
                    </option>
                  ))}
                </select>
              </label>
            </section>
          </div>

          <div className="border-t border-line/80 px-3 py-2">
            <button
              type="button"
              className="w-full border border-line/80 px-2 py-1.5 text-sm text-ink hover:bg-teal-soft/70"
              onClick={() => prefs.reset()}
            >
              {labels.reset}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function SortGlyph({ state }: { state: "idle" | "asc" | "desc" }) {
  return (
    <svg
      className="vp-prefs-sort__glyph"
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 12 16"
      width="12"
      height="16"
      aria-hidden
      data-state={state}
    >
      <path
        className="vp-prefs-sort__up"
        d="M6 2.5 9.5 7H2.5L6 2.5Z"
        fill="currentColor"
      />
      <path
        className="vp-prefs-sort__down"
        d="M6 13.5 2.5 9h7L6 13.5Z"
        fill="currentColor"
      />
    </svg>
  );
}

/** Sortable column header button used with `cycleSort`. Always shows a sort affordance. */
export function TableSortHeader({
  label,
  columnId,
  sort,
  sortable = true,
  onCycle,
  labels,
}: {
  label: string;
  columnId: string;
  sort: TableSortState | null;
  sortable?: boolean;
  onCycle: (columnId: string) => void;
  /** Overrides locale tablePrefs sort strings when provided. */
  labels?: Pick<TablePrefsLabels, "sortColumnNone" | "sortColumnAsc" | "sortColumnDesc">;
}) {
  const catalog = useMessages().tablePrefs;
  const copy = labels ?? catalog;
  if (!sortable) {
    return <span className="vp-prefs-sort__static">{label}</span>;
  }
  const active = sort?.columnId === columnId;
  const direction = active ? sort.direction : null;
  const state = direction === "asc" ? "asc" : direction === "desc" ? "desc" : "idle";
  const ariaLabel = (
    direction === "asc"
      ? copy.sortColumnAsc
      : direction === "desc"
        ? copy.sortColumnDesc
        : copy.sortColumnNone
  ).replace("{column}", label);
  return (
    <button
      type="button"
      className="vp-prefs-sort"
      data-active={active ? "true" : undefined}
      data-dir={direction ?? undefined}
      aria-label={ariaLabel}
      title={ariaLabel}
      onClick={() => onCycle(columnId)}
    >
      <span className="vp-prefs-sort__label">{label}</span>
      <SortGlyph state={state} />
    </button>
  );
}
