"use client";

import type { ReactNode } from "react";

import { PrefsTable, type PrefsTableProps } from "./PrefsTable";
import { TablePrefsControl } from "./TablePrefsControl";
import type { TablePrefsLabels } from "./types";

export type EditablePrefsTableProps<T> = PrefsTableProps<T> & {
  /** Compact heading rendered above the table alongside the column prefs gear. */
  title?: ReactNode;
  /** Optional right-side toolbar slot placed next to the column prefs gear. */
  toolbarEnd?: ReactNode;
  /** Labels for `TablePrefsControl`. Required when `showPrefs` is true. */
  prefsLabels?: TablePrefsLabels;
  /** Show the column-visibility / reorder gear above the table. Defaults to true when `prefsLabels` is supplied. */
  showPrefs?: boolean;
  /** Optional `aria-label` for the outer wrapper region. */
  "aria-label"?: string;
};

/**
 * Editable variation of `PrefsTable` for inline numeric / line-item reconciliation grids.
 * Shares column visibility, order, sorting, and Calm Workshop table chrome with `PrefsTable`,
 * while tightening cell density and styling inline inputs vs. calculated ledger totals.
 */
export function EditablePrefsTable<T>({
  title,
  toolbarEnd,
  prefsLabels,
  showPrefs,
  "aria-label": ariaLabel,
  tableClassName,
  scrollClassName,
  ...tableProps
}: EditablePrefsTableProps<T>) {
  const showGear = (showPrefs ?? Boolean(prefsLabels)) && Boolean(prefsLabels);
  const showHeaderBar = Boolean(title) || Boolean(toolbarEnd) || showGear;

  return (
    <div className="vp-editable-table-wrap space-y-2" aria-label={ariaLabel}>
      {showHeaderBar ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0 flex-1">{title}</div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {toolbarEnd}
            {showGear && prefsLabels ? (
              <TablePrefsControl prefs={tableProps.prefs} labels={prefsLabels} />
            ) : null}
          </div>
        </div>
      ) : null}
      <PrefsTable
        {...tableProps}
        scrollClassName={`vp-editable-table-scroll ${scrollClassName ?? ""}`.trim()}
        tableClassName={`vp-prefs-table--editable ${tableClassName ?? ""}`.trim()}
      />
    </div>
  );
}

export type EditableNumberCellProps = {
  value: string;
  ariaLabel: string;
  onChange: (value: string) => void;
  onCommit?: () => void;
  disabled?: boolean;
  /** Optional trailing unit glyph (e.g. `"%"`) shown inside the cell frame. */
  suffix?: string;
  /** Subtle tint when the operator edited the value away from the parsed baseline. */
  dirty?: boolean;
  /** Highlights invalid input with the semantic block border and `aria-invalid`. */
  invalid?: boolean;
  placeholder?: string;
  widthClassName?: string;
};

/** Right-aligned, tabular-nums inline numeric input tailored for `EditablePrefsTable` cells. */
export function EditableNumberCell({
  value,
  ariaLabel,
  onChange,
  onCommit,
  disabled = false,
  suffix,
  dirty = false,
  invalid = false,
  placeholder,
  widthClassName = "w-24",
}: EditableNumberCellProps) {
  return (
    <span
      className={`vp-editable-cell ${widthClassName} ${dirty ? "vp-editable-cell--dirty" : ""} ${
        invalid ? "vp-editable-cell--invalid" : ""
      }`.trim()}
    >
      <input
        type="text"
        inputMode="decimal"
        aria-label={ariaLabel}
        aria-invalid={invalid || undefined}
        placeholder={placeholder}
        className="vp-editable-cell__input"
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && onCommit) {
            event.preventDefault();
            onCommit();
          }
        }}
      />
      {suffix ? (
        <span className="vp-editable-cell__suffix" aria-hidden="true">
          {suffix}
        </span>
      ) : null}
    </span>
  );
}

export type CalculatedTotalCellProps = {
  /** Formatted calculated amount (or `"—"` when incomplete/invalid). */
  formatted: string;
  /** True when the formula could not be evaluated because of missing or invalid inputs. */
  muted?: boolean;
  /** Optional secondary line (e.g. ex-IVA net subtotal hint). */
  sublabel?: string;
};

/** Read-only calculated ledger cell visually distinct from adjacent editable inputs. */
export function CalculatedTotalCell({ formatted, muted = false, sublabel }: CalculatedTotalCellProps) {
  return (
    <div className="vp-editable-total">
      <span className={`vp-editable-total__value ${muted ? "vp-editable-total__value--muted" : ""}`.trim()}>
        {formatted}
      </span>
      {sublabel ? <span className="vp-editable-total__sub">{sublabel}</span> : null}
    </div>
  );
}
