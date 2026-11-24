---
target: receipt intake AI assist / votes / pending product
total_score: 26
max_score: 40
na_heuristics:
p0_count: 2
p1_count: 2
target_identity: "file:/home/nkwn/Projects/AgroRB/Piggies-VetPharma-Track/modules/frontend/src/app/(app)/procurement/receipt-intake/ReceiptIntakeClient.tsx"
target_fingerprint: "sha256:236ee1a3f713b8753364bb5ffc8fe3d24c6fd3ee6f7bb28c1388c3ab05c99b3f"
target_path: /home/nkwn/Projects/AgroRB/Piggies-VetPharma-Track/modules/frontend/src/app/(app)/procurement/receipt-intake/ReceiptIntakeClient.tsx
timestamp: 2026-11-19T04-14-18Z
slug: nt-receipt-intake-receiptintakeclient-tsx-bdec56fb
closed: true
---

# Critique: Receipt intake AI assist

**Target:** `modules/frontend/src/app/(app)/procurement/receipt-intake/ReceiptIntakeClient.tsx`
**Mode:** Operate (Calm Workshop)
**Live:** preprod still emoji votes; local WIP stroke icons

## Design Health Score

| #         | Heuristic                       | Score     | Key Issue                                      |
| --------- | ------------------------------- | --------- | ---------------------------------------------- |
| 1         | Visibility of System Status     | 3         | Auto catalog provision on open is quiet        |
| 2         | Match System / Real World       | 2         | Raw `row.kind`, noise/merchandise reasons      |
| 3         | User Control and Freedom        | 3         | Votes gated; cancel/dismiss present            |
| 4         | Consistency and Standards       | 3         | Preprod emoji vs DESIGN stroke thumbs          |
| 5         | Error Prevention                | 2         | One-click catalog apply without confirm        |
| 6         | Recognition Rather Than Recall  | 2         | Draft + AI + OCR three parallel lists          |
| 7         | Flexibility and Efficiency      | 3         | Apply chips, near matches, bulk provision      |
| 8         | Aesthetic and Minimalist Design | 2         | Triple nested scroll in one panel              |
| 9         | Error Recovery                  | 3         | ErrorPanel, blocking codes, already-registered |
| 10        | Help and Documentation          | 3         | helpSlug + feedback hint easy to miss          |
| **Total** |                                 | **26/40** | **Acceptable**                                 |

## Design Specificity Verdict

**Mostly product-specific** (spine location, DEC-RI-5, VFD dialog, tokenized AI chrome). Partly interchangeable as generic “doc AI triage” (kind chips, L-index, thumbs).

**Deterministic scan:** 0 findings on ReceiptIntakeClient.tsx and globals.css.
**Visual overlays:** Injection failed on HTTPS preprod (mixed content). No overlay. Live still shows emoji 👍/👎.

## Overall Impression

Strong Calm Workshop AI chrome in local WIP; the review surface still asks operators to reconcile three line lists and two warn-chip languages at once.

## What's Working

1. DESIGN-faithful `.vp-ai-assist-panel` / vote teal–warn states with reduced-motion.
2. Pending product as interactive warn → attribute dialog with medical branching.
3. Honest store-and-review feedback copy.

## Priority Issues

1. **[P0] Three competing catalog workflows** — draft unmatched, AI apply/near-match, DetailDialog create with no single primary path.
2. **[P0] Regulated signal split** — DEC-RI-5 and “Pending product” share `.vp-badge-warn`.
3. **[P1] Developer-facing `row.kind` in UI**
4. **[P1] Silent auto-provision on open**
5. **[P2] Triple nested scroll** + vote disabled in pending_approval while catalog still editable

## Persona Red Flags

- Barn staff: checksum, kind tokens, lookalike warn badges
- Inventory manager: silent auto catalog; supplier form vs result supplier
- First-timer: “no stock” vs Load order; icon-only votes

## Minor Observations

- Vote group aria-label concatenates up/down
- Near-match score only in title
- Full SHA256 in operator panel
- Deploy drift emoji vs stroke

## Questions to Consider

1. If AI assist is present, does the raw extraction list still earn its pixels?
2. Should catalog resolution live only in the AI panel?
3. Should DEC-RI-5 be a distinct visual species from pending product?
4. Should votes sit apart from provisioning actions?
