---
target: Catalog Create / Search & list
total_score: 27
max_score: 40
na_heuristics:
p0_count: 0
p1_count: 3
target_identity: "file:/home/nkwn/Projects/AgroRB/Piggies-VetPharma-Track/modules/frontend/src/app/(app)/catalog/CatalogClient.tsx"
target_fingerprint: "sha256:3006c78f6610b3cf707fb33932fd62d10a1cc32116a9bd3d98a648ecf3caa9b3"
target_path: /home/nkwn/Projects/AgroRB/Piggies-VetPharma-Track/modules/frontend/src/app/(app)/catalog/CatalogClient.tsx
timestamp: 2026-10-30T19-22-20Z
slug: end-src-app-app-catalog-catalogclient-tsx-05337c66
---

Method: dual-agent (A: 0fef81f4-cf61-406b-93e9-0d50893e4e31 · B: d0b4bbd1-880b-45aa-9a04-06e5cf310544)

## Design Health Score

| Total | 27/40 | Acceptable |

## Priority Issues

### [P1] Silent empty Search & list

### [P1] Create stacks two full forms with competing CTAs

### [P1] Soft-deactivate without confirmation

### [P2] List shows raw item_class

### [P3] Header filter vs Create tab

## Strengths

Domain model visible; Calm Workshop craft; Help density.

## Persona Red Flags

Inventory manager: empty list, dual forms, one-click deactivate.

## Resolution (polish + optimize 2026-10-30)

- **P1 empty Search & list:** empty products/items CTAs → Create; items empty routes to product-first when no active products.
- **P1 create sequencing:** supplier-item form gated until ≥1 active reference product; locked panel copy.
- **P1 deactivate confirm:** `window.confirm` on product and item soft-deactivate.
- **P2 class labels:** humanized `item_class` in list, detail, and sort.
- **Optimize:** `useDeferredValue` on catalog header `q`; create submits use `vp-btn-primary`.
