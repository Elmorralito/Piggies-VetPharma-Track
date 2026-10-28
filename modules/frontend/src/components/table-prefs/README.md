# Table prefs (organize / configure)

Reusable gear control for **column visibility**, **column order**, and **row sorting**. Prefs persist in `localStorage`.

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

Headers / cells: iterate `prefs.visibleColumns`. Use `TableSortHeader` + `prefs.cycleSort` for clickable sort (asc → desc → clear). Keep row actions in the `pinned: "last"` column.

## Labels

`messages.tablePrefs` (en_US + es_LATAM) covers gear aria-label, panel copy, sort, reset.

## Adopt on another table

1. Define stable `tableId` + `TableColumnDef[]`.
2. Call `useTablePrefs`.
3. Place `TablePrefsControl` near the heading.
4. Render from `visibleColumns` and `sortRows`.
