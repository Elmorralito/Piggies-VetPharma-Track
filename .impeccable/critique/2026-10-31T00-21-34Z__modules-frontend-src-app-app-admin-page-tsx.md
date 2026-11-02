---
target: Organization admin console main
total_score: 25
max_score: 40
na_heuristics:
p0_count: 0
p1_count: 3
target_identity: "file:/home/nkwn/Projects/AgroRB/Piggies-VetPharma-Track/modules/frontend/src/app/(app)/admin/page.tsx"
target_fingerprint: "sha256:97750f76395c65cd733b48f06a8cebc4be21d33d1ab0620f035e08d966a11b7b"
target_path: /home/nkwn/Projects/AgroRB/Piggies-VetPharma-Track/modules/frontend/src/app/(app)/admin/page.tsx
timestamp: 2026-10-31T00-21-34Z
slug: modules-frontend-src-app-app-admin-page-tsx
---

# Critique: Organization admin console

**Target:** modules/frontend/src/app/(app)/admin/page.tsx
**Mode:** Operate

## Design Health Score

| #         | Heuristic                       | Score     | Key Issue                                                    |
| --------- | ------------------------------- | --------- | ------------------------------------------------------------ |
| 1         | Visibility of System Status     | 3         | Saved messages + On/Off chips; weak in-flight busy feedback  |
| 2         | Match System / Real World       | 2         | JWT / Redis / live-grants jargon for farm org admins         |
| 3         | User Control and Freedom        | 3         | Dialogs close; module-off lacks confirm/undo                 |
| 4         | Consistency and Standards       | 2         | One grid mixes links, live editors, and dialog openers       |
| 5         | Error Prevention                | 2         | Instant module disable and blur-save idle without guardrails |
| 6         | Recognition Rather Than Recall  | 3         | Labels/help present; dense peer tile wall                    |
| 7         | Flexibility and Efficiency      | 2         | One dialog per module; no bulk path                          |
| 8         | Aesthetic and Minimalist Design | 2         | Equal-weight tiles flatten hierarchy                         |
| 9         | Error Recovery                  | 3         | ErrorPanel + guidance                                        |
| 10        | Help and Documentation          | 3         | Manual + tile help; jargon dilutes                           |
| **Total** |                                 | **25/40** | Acceptable–Good band                                         |

## Design Specificity Verdict

**LLM:** Domain copy (FEFO, pens/bins) is product-true, but composition is a generic SaaS settings tile grid.

**Deterministic scan:** CLI `detect` on admin → `[]` clean. Live Detect(3): shell Working location 10px; search placeholder ~2.9:1; advisory straggler on subtitle. Extra: active nav contrast measured ~2.34:1 (shell; code intends text-white — verify).

**Visual overlays:** Injected in Assessment B tab; Detect(3) painted.

## Overall Impression

Solid Operate restraint and progressive disclosure into dialogs; biggest gap is IA/affordance sameness plus engineer-facing copy on a high-stakes org control surface.

## What's Working

1. Progressive disclosure (tiles → DetailDialog)
2. Status chips + pending access-request badge
3. Calm Workshop palette / restrained chrome

## Priority Issues

1. **[P1] Wall of equal options** — 6+9 peer tiles; Fix: hierarchy / section split — `/impeccable layout` + `/impeccable distill`
2. **[P1] Mixed interaction metaphors** — links vs live inputs vs dialogs look alike — `/impeccable layout`
3. **[P1] Module-off without confirm/undo** — `/impeccable harden`
4. **[P2] Audience mismatch (JWT/Redis)** — `/impeccable clarify`
5. **[P2] Subtitle/IA drift** (access-only story vs full org hub) — `/impeccable clarify`

## Persona Red Flags

- Power user: nine dialogs, no bulk
- Careful admin: module-off + blur-save without confirm
- First-timer: JWT/FEFO/Configured without plain onboarding

## Minor Observations

- Balance under Management while dialog-shaped
- Counts always “Configured”
- Shell touch targets / placeholder contrast

## Questions to Consider

- Primary job of first viewport: people, modules, or policy?
- Inline toggles vs confirm+undo for module-off?
