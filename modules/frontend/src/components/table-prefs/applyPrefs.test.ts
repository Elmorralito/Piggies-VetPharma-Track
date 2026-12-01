import assert from "node:assert/strict";
import test from "node:test";

import {
  countActiveFilters,
  filterRowsByPrefs,
  hasFilterableTypedColumns,
  isFilterActive,
  matchesColumnFilter,
  resolveFilterableColumns,
  sortRowsByPrefs,
} from "./filterRows.ts";
import type { TableColumnDef, TableColumnFilterMap } from "./types.ts";

type DemoRow = {
  id: string;
  file: string;
  state: string;
  receiptDate: string | null;
  uploadedAt: string;
  pages: number | null;
  active: boolean;
};

const ROWS: DemoRow[] = [
  {
    id: "1",
    file: "Invoice-Alpha.pdf",
    state: "needs_review",
    receiptDate: "2026-11-10",
    uploadedAt: "2026-11-10T15:20:00Z",
    pages: 3,
    active: true,
  },
  {
    id: "2",
    file: "Packing-Beta.pdf",
    state: "finalized",
    receiptDate: "2026-11-20",
    uploadedAt: "2026-11-21T08:00:00Z",
    pages: 1,
    active: false,
  },
  {
    id: "3",
    file: "Invoice-Gamma.pdf",
    state: "needs_review",
    receiptDate: null,
    uploadedAt: "2026-11-25T18:45:00Z",
    pages: null,
    active: true,
  },
];

function extractValue(row: DemoRow, columnId: string) {
  switch (columnId) {
    case "file":
      return row.file;
    case "state":
      return row.state;
    case "receipt_date":
      return row.receiptDate;
    case "uploaded_at":
      return row.uploadedAt;
    case "pages":
      return row.pages;
    case "active":
      return row.active;
    default:
      return null;
  }
}

test("hasFilterableTypedColumns ignores untyped and pinned columns", () => {
  const legacyCols: TableColumnDef[] = [
    { id: "file", label: "File" },
    { id: "actions", label: "", pinned: "last" },
  ];
  assert.equal(hasFilterableTypedColumns(legacyCols), false);

  const typedCols: TableColumnDef[] = [
    { id: "file", label: "File", dataType: "text" },
    { id: "internal", label: "Internal", dataType: "text", filterable: false },
    { id: "actions", label: "", pinned: "last", filterable: false },
  ];
  assert.equal(hasFilterableTypedColumns(typedCols), true);
  assert.deepEqual(
    resolveFilterableColumns(typedCols, { columnOrder: ["file", "internal"] }).map((c) => c.id),
    ["file"],
  );
});

test("typed column filters match text, select, boolean, date ranges, and number ranges", () => {
  assert.equal(matchesColumnFilter("Invoice-Alpha.pdf", { type: "text", value: " alpha " }), true);
  assert.equal(matchesColumnFilter(null, { type: "text", value: "alpha" }), false);

  assert.equal(matchesColumnFilter("needs_review", { type: "select", value: "needs_review" }), true);
  assert.equal(matchesColumnFilter("finalized", { type: "select", value: "needs_review" }), false);
  assert.equal(
    matchesColumnFilter("needs_review", { type: "select", values: ["finalized", "needs_review"] }),
    true,
  );
  assert.equal(
    matchesColumnFilter(["alpha", "beta"], { type: "select", values: ["beta", "gamma"] }),
    true,
  );
  assert.equal(
    matchesColumnFilter(["alpha"], { type: "select", values: ["beta"] }),
    false,
  );

  assert.equal(matchesColumnFilter(true, { type: "boolean", value: "true" }), true);
  assert.equal(matchesColumnFilter(false, { type: "boolean", value: "true" }), false);
  assert.equal(matchesColumnFilter(0, { type: "boolean", value: "false" }), false);

  assert.equal(
    matchesColumnFilter("2026-11-10T15:20:00Z", {
      type: "date",
      from: "2026-11-10",
      to: "2026-11-20",
    }),
    true,
  );
  assert.equal(matchesColumnFilter(null, { type: "date", from: "2026-11-01" }), false);

  assert.equal(matchesColumnFilter(3, { type: "number", min: "1", max: "3" }), true);
  assert.equal(matchesColumnFilter("0", { type: "number", min: "0", max: "1" }), true);
  assert.equal(matchesColumnFilter(null, { type: "number", min: "0" }), false);
});

test("filterRowsByPrefs composes across active columns and counts active filters", () => {
  const emptyFilters: TableColumnFilterMap = {
    file: { type: "text", value: "   " },
    pages: { type: "number", min: "", max: "" },
  };
  assert.equal(isFilterActive(emptyFilters.file), false);
  assert.equal(countActiveFilters(emptyFilters), 0);
  assert.equal(filterRowsByPrefs(ROWS, emptyFilters, extractValue).length, 3);

  const filters: TableColumnFilterMap = {
    file: { type: "text", value: "invoice" },
    state: { type: "select", value: "needs_review" },
    uploaded_at: { type: "date", from: "2026-11-10", to: "2026-11-26" },
    pages: { type: "number", min: "2" },
    active: { type: "boolean", value: "true" },
  };
  assert.equal(countActiveFilters(filters), 5);
  const filtered = filterRowsByPrefs(ROWS, filters, extractValue);
  assert.deepEqual(
    filtered.map((r) => r.id),
    ["1"],
  );

  const sortedByFileDesc = sortRowsByPrefs(
    filterRowsByPrefs(
      ROWS,
      { file: { type: "text", value: "invoice" } },
      extractValue,
    ),
    { columnId: "file", direction: "desc" },
    extractValue,
  );
  assert.deepEqual(
    sortedByFileDesc.map((r) => r.id),
    ["3", "1"],
  );
});
