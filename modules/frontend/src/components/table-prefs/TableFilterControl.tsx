"use client";

import { useEffect, useId, useRef, useState } from "react";

import { selectFilterValues } from "./filterRows";
import type { TableColumnDef, TableColumnFilter, TablePrefsLabels } from "./types";
import type { UseTablePrefsResult } from "./useTablePrefs";

function FilterIcon({ className }: { className?: string }) {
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
      <path d="M3 5h18l-7 8v6l-4-2v-4L3 5Z" />
    </svg>
  );
}

type TableFilterControlProps = {
  prefs: UseTablePrefsResult;
  labels: TablePrefsLabels;
  className?: string;
};

function TypedFilterInput({
  column,
  filter,
  labels,
  onChange,
}: {
  column: TableColumnDef;
  filter: TableColumnFilter | undefined;
  labels: TablePrefsLabels;
  onChange: (next: TableColumnFilter | null) => void;
}) {
  const dataType = column.dataType ?? "text";

  if (dataType === "select" && column.filterOptions && column.filterOptions.length > 0) {
    const selected = filter?.type === "select" ? selectFilterValues(filter) : [];
    const selectedSet = new Set(selected);
    return (
      <fieldset className="space-y-1.5" aria-label={column.label}>
        <legend className="sr-only">{column.label}</legend>
        <div className="max-h-40 space-y-1 overflow-y-auto pr-0.5">
          {column.filterOptions.map((opt) => {
            const checked = selectedSet.has(opt.value);
            return (
              <label
                key={opt.value}
                className="flex cursor-pointer items-center gap-2 text-sm text-ink"
              >
                <input
                  type="checkbox"
                  className="h-3.5 w-3.5 shrink-0 accent-teal"
                  checked={checked}
                  onChange={() => {
                    const next = checked
                      ? selected.filter((value) => value !== opt.value)
                      : [...selected, opt.value];
                    onChange(next.length > 0 ? { type: "select", values: next } : null);
                  }}
                />
                <span className="min-w-0 truncate">{opt.label}</span>
              </label>
            );
          })}
        </div>
      </fieldset>
    );
  }

  if (dataType === "boolean") {
    const val = filter?.type === "boolean" ? filter.value : "";
    return (
      <select
        aria-label={column.label}
        className="w-full border border-line bg-surface-raised px-2 py-1.5 text-sm text-ink"
        value={val}
        onChange={(event) => {
          const nextVal = event.target.value;
          if (nextVal === "true" || nextVal === "false") {
            onChange({ type: "boolean", value: nextVal });
          } else {
            onChange(null);
          }
        }}
      >
        <option value="">{labels.filterAll}</option>
        <option value="true">{labels.filterYes}</option>
        <option value="false">{labels.filterNo}</option>
      </select>
    );
  }

  if (dataType === "date") {
    const from = filter?.type === "date" ? (filter.from ?? "") : "";
    const to = filter?.type === "date" ? (filter.to ?? "") : "";
    return (
      <div className="grid grid-cols-2 gap-1.5">
        <label className="space-y-0.5 text-xs text-ink-muted">
          <span>{labels.filterFrom}</span>
          <input
            type="date"
            aria-label={`${column.label} — ${labels.filterFrom}`}
            className="w-full border border-line bg-surface-raised px-1.5 py-1 text-xs text-ink"
            value={from}
            onChange={(event) => {
              const nextFrom = event.target.value;
              if (!nextFrom && !to) onChange(null);
              else onChange({ type: "date", from: nextFrom || undefined, to: to || undefined });
            }}
          />
        </label>
        <label className="space-y-0.5 text-xs text-ink-muted">
          <span>{labels.filterTo}</span>
          <input
            type="date"
            aria-label={`${column.label} — ${labels.filterTo}`}
            className="w-full border border-line bg-surface-raised px-1.5 py-1 text-xs text-ink"
            value={to}
            onChange={(event) => {
              const nextTo = event.target.value;
              if (!from && !nextTo) onChange(null);
              else onChange({ type: "date", from: from || undefined, to: nextTo || undefined });
            }}
          />
        </label>
      </div>
    );
  }

  if (dataType === "number") {
    const min = filter?.type === "number" ? (filter.min ?? "") : "";
    const max = filter?.type === "number" ? (filter.max ?? "") : "";
    return (
      <div className="grid grid-cols-2 gap-1.5">
        <input
          type="number"
          step="any"
          aria-label={`${column.label} — ${labels.filterMin}`}
          placeholder={labels.filterMin}
          className="w-full border border-line bg-surface-raised px-2 py-1 text-xs text-ink tabular-nums"
          value={min}
          onChange={(event) => {
            const nextMin = event.target.value;
            if (!nextMin && !max) onChange(null);
            else onChange({ type: "number", min: nextMin || undefined, max: max || undefined });
          }}
        />
        <input
          type="number"
          step="any"
          aria-label={`${column.label} — ${labels.filterMax}`}
          placeholder={labels.filterMax}
          className="w-full border border-line bg-surface-raised px-2 py-1 text-xs text-ink tabular-nums"
          value={max}
          onChange={(event) => {
            const nextMax = event.target.value;
            if (!min && !nextMax) onChange(null);
            else onChange({ type: "number", min: min || undefined, max: nextMax || undefined });
          }}
        />
      </div>
    );
  }

  const textVal = filter?.type === "text" ? filter.value : "";
  return (
    <input
      type="search"
      aria-label={column.label}
      placeholder={labels.filterContainsPlaceholder}
      className="w-full border border-line bg-surface-raised px-2 py-1.5 text-sm text-ink"
      value={textVal}
      onChange={(event) => {
        const nextVal = event.target.value;
        onChange(nextVal.length > 0 ? { type: "text", value: nextVal } : null);
      }}
    />
  );
}

/** Typed per-column filter popover positioned alongside `TablePrefsControl`. */
export function TableFilterControl({ prefs, labels, className }: TableFilterControlProps) {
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
    if (open) panelRef.current?.querySelector<HTMLElement>("input, select, button")?.focus();
  }, [open]);

  if (prefs.filterableColumns.length === 0) return null;

  const activeCount = prefs.activeFilterCount;
  const activeBadgeLabel = labels.filterActiveCount.replace("{count}", String(activeCount));

  return (
    <div className={`relative inline-flex ${className ?? ""}`}>
      <button
        ref={buttonRef}
        type="button"
        className={`inline-flex h-9 items-center justify-center gap-1.5 rounded-sm border text-ink transition-colors ${
          activeCount > 0 ? "px-2.5" : "w-9"
        } ${
          open || activeCount > 0
            ? "border-teal bg-teal/10 text-teal-deep"
            : "border-line/80 bg-surface-raised/70 hover:bg-teal-soft/70"
        }`}
        aria-label={activeCount > 0 ? `${labels.filterAria} (${activeBadgeLabel})` : labels.filterAria}
        aria-expanded={open}
        aria-controls={panelId}
        title={labels.filterAria}
        onClick={() => setOpen((v) => !v)}
      >
        <FilterIcon className="h-4 w-4 shrink-0" />
        {activeCount > 0 ? (
          <span className="text-xs font-semibold tabular-nums">{activeCount}</span>
        ) : null}
      </button>

      {open ? (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-modal="false"
          aria-labelledby={titleId}
          className="absolute right-0 top-full z-40 mt-1 w-[min(100vw-2rem,22rem)] border border-line/80 bg-surface-raised shadow-md"
        >
          <div className="flex items-start justify-between gap-2 border-b border-line/80 px-3 py-2">
            <div>
              <p id={titleId} className="text-sm font-medium text-ink">
                {labels.filterPanelTitle}
              </p>
              {activeCount > 0 ? (
                <p className="text-xs text-teal-deep">{activeBadgeLabel}</p>
              ) : null}
            </div>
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

          <div className="max-h-[min(70vh,26rem)] space-y-3 overflow-y-auto px-3 py-3">
            {prefs.filterableColumns.map((col) => {
              const current = prefs.filters[col.id];
              return (
                <div
                  key={col.id}
                  className="space-y-1.5 border border-line/60 bg-surface-raised/40 px-2.5 py-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-ink">{col.label}</span>
                    {current ? (
                      <button
                        type="button"
                        className="text-xs text-teal-deep underline-offset-2 hover:underline"
                        onClick={() => prefs.clearFilter(col.id)}
                      >
                        {labels.filterClearColumn}
                      </button>
                    ) : null}
                  </div>
                  <TypedFilterInput
                    column={col}
                    filter={current}
                    labels={labels}
                    onChange={(next) => prefs.setFilter(col.id, next)}
                  />
                </div>
              );
            })}
          </div>

          <div className="border-t border-line/80 px-3 py-2">
            <button
              type="button"
              disabled={activeCount === 0}
              className="w-full border border-line/80 px-2 py-1.5 text-sm text-ink disabled:opacity-40 hover:bg-teal-soft/70"
              onClick={() => prefs.clearFilters()}
            >
              {labels.filterClearAll}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
