# Table prefs (organize / configure)

Reusable gear control for **column visibility**, **column order**, **row sorting**, and **rows per page**. Prefs persist in `localStorage`. Pair with `TablePagination` + `pageRows` / `usePagedList` for list paging (client slice or as the page size passed to cursor-paginated APIs).

## Standard shell (`PrefsTablePanel` + `PrefsTable`)

Use these when adopting a new list so chrome and table markup stay consistent:

```tsx
import {
  PrefsTable,
  PrefsTablePanel,
  usePagedList,
  useTablePrefs,
} from "@/components/table-prefs";

const prefs = useTablePrefs("module.list", columns, { userId });
const paging = usePagedList(sorted, prefs.pageSize);

<PrefsTablePanel
  title={…}
  description={…}           // optional
  prefs={prefs}
  prefsLabels={t.tablePrefs}
  showPrefs={rows.length > 0}
  refresh={{ label: t.common.refresh, busy, onClick: reload }}
>
  <PrefsTable
    prefs={prefs}
    rows={paging.pageRows}
    getRowKey={(row) => row.id}
    renderCell={(col, row) => /* cell contents only */}
    empty={<p className="text-sm text-ink-muted">…</p>}
    pagination={{
      labels: t.tablePagination,
      pageIndex: paging.pageIndex,
      pageCount: paging.pageCount,
      total: paging.total,
      pageSize: paging.pageSize,
      onPageChange: paging.setPageIndex,
    }}
  />
</PrefsTablePanel>
```

For multi-row bodies (inline editors), pass `renderBody` instead of relying on the default `<tr>` loop. Cursor lists use `pagination={{ mode: "cursor", … }}`.

## Storage keys

| Scope         | Key                                  |
| ------------- | ------------------------------------ |
| Shared device | `vp.tablePrefs.<tableId>`            |
| Per user      | `vp.tablePrefs.u.<userId>.<tableId>` |

Examples already wired: `catalog.products`, `catalog.items`.

## API

```tsx
import {
  TablePrefsControl,
  TableSortHeader,
  useTablePrefs,
  type TableColumnDef,
} from "@/components/table-prefs";

const columns = useMemo<TableColumnDef[]>(
  () => [
    { id: "code", label: messages.common.code },
    { id: "name", label: messages.common.name },
    // Always last; not toggleable / reorderable
    { id: "actions", label: "", pinned: "last", sortable: false },
  ],
  [messages],
);

const prefs = useTablePrefs("myModule.list", columns, {
  userId: auth?.user_id, // optional
});

const sorted = useMemo(
  () => prefs.sortRows(rows, (row, columnId) => /* comparable */ row[columnId]),
  [prefs, rows],
);
```

Toolbar:

```tsx
<TablePrefsControl prefs={prefs} labels={messages.tablePrefs} />
```

Paging (after filter + `prefs.sortRows`):

```tsx
const [pageIndex, setPageIndex] = useState(0);
const paging = useMemo(
  () => pageRows(sorted, pageIndex, prefs.pageSize),
  [sorted, pageIndex, prefs.pageSize],
);
// render paging.pageRows; footer:
<TablePagination
  labels={messages.tablePagination}
  pageIndex={paging.pageIndex}
  pageCount={paging.pageCount}
  total={sorted.length}
  pageSize={prefs.pageSize}
  onPageChange={setPageIndex}
/>;
```

For server cursor lists, pass `limit: String(prefs.pageSize)` to the API and use:

```tsx
<TablePagination
  mode="cursor"
  labels={messages.tablePagination}
  count={pageItems.length}
  hasPrevious={prevStack.length > 0}
  hasNext={Boolean(nextCursor)}
  onPrevious={goPrev}
  onNext={goNext}
/>
```

Headers / cells: iterate `prefs.visibleColumns`. Use `TableSortHeader` + `prefs.cycleSort` for clickable sort (asc → desc → clear). Keep row actions in the `pinned: "last"` column.

## Labels

`messages.tablePrefs` and `messages.tablePagination` (en_US + es_LATAM).

## Adopt on another table

1. Define stable `tableId` + `TableColumnDef[]`.
2. Call `useTablePrefs`.
3. Place `TablePrefsControl` near the heading.
4. Render from `visibleColumns` and `sortRows`.
