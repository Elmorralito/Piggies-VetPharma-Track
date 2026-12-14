---
name: VetPharma Track
description: Calm Workshop — farm-ops workbench with moss/teal discipline and tactile feedback
colors:
  working-teal: "#1a5f58"
  teal-deep: "#124640"
  teal-soft: "#cfe3df"
  bark-ink: "#121c18"
  ink-muted: "#3a4a43"
  ink-placeholder: "#556860"
  control: "#2f3a35"
  control-fg: "#f4f7f3"
  moss-ground: "#cfd8ce"
  ground-deep: "#b7c4b4"
  surface: "#e8eee7"
  surface-raised: "#f4f7f3"
  surface-sunken: "#dfe6dd"
  line: "#a8b5a6"
  line-strong: "#8a9987"
  block: "#9a3426"
  block-soft: "#f0d9d4"
  warn: "#805c0e"
  warn-soft: "#f3e8c8"
  ok: "#2a6b45"
  ok-soft: "#d5e8dc"
  chart-fresh: "#1e8a56"
  chart-hot: "#d24b2c"
  chart-amber: "#c8860d"
  focus: "#1a5f58"
typography:
  display:
    fontFamily: "Atkinson Hyperlegible, Segoe UI, sans-serif"
    fontSize: "3.75rem"
    fontWeight: 700
    lineHeight: 0.92
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Atkinson Hyperlegible, Segoe UI, sans-serif"
    fontSize: "1.875rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Atkinson Hyperlegible, Segoe UI, sans-serif"
    fontSize: "1.65rem"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "-0.02em"
  body:
    fontFamily: "Atkinson Hyperlegible, Segoe UI, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.45
    letterSpacing: "0.005em"
  label:
    fontFamily: "Atkinson Hyperlegible, Segoe UI, sans-serif"
    fontSize: "0.6875rem"
    fontWeight: 500
    lineHeight: 1.3
    letterSpacing: "0.04em"
  mono:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.4
    letterSpacing: "0.02em"
rounded:
  sm: "2px"
  md: "4px"
  lg: "8px"
spacing:
  page-x: "1rem"
  page-x-sm: "2rem"
  page-x-lg: "2.5rem"
  panel: "1.1rem 1.15rem"
  nav-item: "0.625rem 0.75rem"
components:
  button-primary:
    backgroundColor: "{colors.bark-ink}"
    textColor: "{colors.surface-raised}"
    rounded: "{rounded.sm}"
    padding: "0.5rem 1rem"
    typography: "{typography.body}"
  button-primary-hover:
    backgroundColor: "{colors.bark-ink}"
    textColor: "{colors.surface-raised}"
    rounded: "{rounded.sm}"
  button-auth:
    backgroundColor: "{colors.working-teal}"
    textColor: "{colors.surface-raised}"
    rounded: "{rounded.sm}"
    padding: "0.8rem 1rem"
    typography: "{typography.body}"
  button-auth-hover:
    backgroundColor: "{colors.teal-deep}"
    textColor: "{colors.surface-raised}"
    rounded: "{rounded.sm}"
  button-ghost:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.bark-ink}"
    rounded: "{rounded.sm}"
    padding: "0.5rem 1rem"
  input:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.bark-ink}"
    rounded: "{rounded.sm}"
    padding: "0.5rem 0.625rem"
  panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.bark-ink}"
    rounded: "{rounded.md}"
    padding: "{spacing.panel}"
  nav-active:
    backgroundColor: "{colors.working-teal}"
    textColor: "#ffffff"
    rounded: "{rounded.md}"
    padding: "{spacing.nav-item}"
  callout-warn:
    backgroundColor: "{colors.warn-soft}"
    textColor: "{colors.warn}"
    rounded: "{rounded.md}"
    padding: "0.625rem 0.75rem"
  badge-warn:
    backgroundColor: "{colors.warn-soft}"
    textColor: "{colors.warn}"
    rounded: "{rounded.sm}"
    padding: "0.125rem 0.4rem"
    typography: "{typography.label}"
  badge-decision:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.bark-ink}"
    rounded: "{rounded.sm}"
    padding: "0.125rem 0.4rem"
    typography: "{typography.mono}"
  segment-active:
    backgroundColor: "{colors.working-teal}"
    textColor: "{colors.surface-raised}"
    rounded: "{rounded.sm}"
    padding: "0.28rem 0.62rem"
    typography: "{typography.label}"
  ai-assist-panel:
    backgroundColor: "{colors.teal-soft}"
    textColor: "{colors.bark-ink}"
    rounded: "{rounded.md}"
    padding: "0.75rem 0.85rem"
  ai-vote-up:
    backgroundColor: "{colors.teal-soft}"
    textColor: "{colors.teal-deep}"
    rounded: "{rounded.sm}"
    padding: "0.2rem 0.35rem"
  ai-vote-down:
    backgroundColor: "{colors.warn-soft}"
    textColor: "{colors.warn}"
    rounded: "{rounded.sm}"
    padding: "0.2rem 0.35rem"
---

# Design System: VetPharma Track

## Overview

**Creative North Star: "The Calm Workshop"**

VetPharma Track should feel like a **compliance desk in a barn workshop**: cool moss wash underfoot, bark-ink tools on the bench, and a ledger that never lies. Every screen prioritizes accountable stock truth — codes, lots, warnings, and commits read as evidence, not decoration. Chrome stays quiet so FEFO/VFD gates, site scope, and status chips stay unmistakable. Working Teal marks place, focus, and sign-in only; workbench commits stay bark ink so teal never competes with a regulated action. Reject purple SaaS glow and cream-and-terracotta “editorial farm” kits outright.

Personality is **accountable first, then practical, quick, and flexible**. Controls answer in ~140–160ms with a light teal wash and a 1px press; authored continuity (page fade, AI settle, Balance pan) shares `cubic-bezier(0.16, 1, 0.3, 1)` and never blocks the next click. Honor `prefers-reduced-motion` — keep state color, drop travel. Teach with press and focus, never theatre: the UI should feel auditable under pressure. Type is hyperlegible for mixed skill levels (Atkinson Hyperlegible); codes, lots, and SKUs stay IBM Plex Mono so identifiers remain scannable. Brand presence is the **Wink** mark (Working Teal squircle + off-white dissolving cross), the **AgroRB** parent eyebrow, and the **VetPharma Track** wordmark — assets under `modules/frontend/public/brand/` and `docs/brand/`.

**Key Characteristics:**

- Wink mark + AgroRB eyebrow + VetPharma Track wordmark
- Moss paper ground + bark ink tools + one Working Teal accent (`#1a5f58` — matches the mark fill)
- Evidence-first hierarchy: codes, status, and commits outrank ornament
- Soft-layered depth (tonal panels + soft/lift shadows), not heavy Material elevation
- Tight radii (2–4px typical; 8px only for large overlays; mark squircle ~22% corner)
- Tactile-and-quick controls; motion teaches continuity, never performs
- Insights charts stay ledger-like: series color + hatch, pan that follows scrub
- Explicit anti-kits: no cream+terracotta, no purple SaaS glow

## Colors

A cool farm-ops palette: moss wash backgrounds, deep bark text, Working Teal for wayfinding and focus, bark ink for workbench commits, and reserved status reds, ambers, and greens. Canonical values live as CSS custom properties on `:root` in `modules/frontend/src/app/globals.css`.

### Primary

- **Working Teal** (`#1a5f58` / `--teal`): Active navigation, focus ring, auth primary (`.login-primary`), and link emphasis. Pair with **Teal Deep** (`#124640`) for auth-primary hover and **Teal Soft** (`#cfe3df`) for hover washes. Focus glow uses `--teal-glow` (18% teal over transparent). Workbench submit buttons do not use this fill.

### Neutral

- **Bark Ink** (`#121c18` / `--ink`): Primary text and dark chrome (sticky header).
- **Ink Muted** (`#3a4a43`): Secondary labels and help text.
- **Ink Placeholder** (`#556860` / `--ink-placeholder`): Input placeholders only — quieter than muted, still AA on raised/surface fields.
- **Moss Ground** (`#cfd8ce`) / **Ground Deep** (`#b7c4b4`): Fixed atmospheric page background (radial + linear wash).
- **Surface / Raised / Sunken** (`#e8eee7` / `#f4f7f3` / `#dfe6dd`): Panels, inputs, recessed wells.
- **Line / Line Strong** (`#a8b5a6` / `#8a9987`): Borders; strengthen on hover.
- **Control / Control FG** (`#2f3a35` / `#f4f7f3`): Circular/icon controls on dark surfaces.

### Secondary (status only — not brand accents)

- **Block** (`#9a3426`) + soft: destructive / blocked / inactive flags.
- **Warn** (`#805c0e`) + soft (`#f3e8c8`): caution callouts (`.vp-callout-warn`) and compact status chips (`.vp-badge-warn`); warn text must remain AA on soft (≥4.5:1). Do not substitute raw Tailwind amber utilities.
- **Ok** (`#2a6b45`) + soft: success messages (`.vp-success`).
- **Chart Fresh** (`#1e8a56` / `--chart-fresh`) / **Chart Hot** (`#d24b2c` / `--chart-hot`) / **Chart Amber** (`#c8860d` / `--chart-amber`): Insights series only. Purchase trends use fresh vs hot (under vs over). Balance history maps ordered → Teal Deep (`--bh-ordered`), received → Chart Amber (`--bh-received`), consumed → Chart Hot (`--bh-consumed`). Not brand accents — data semantics beside Working Teal for “on trend.”

### Named Rules

**The One Teal Rule.** Working Teal is the only brand accent, and it marks place, focus, and sign-in. Workbench commit buttons are bark ink. Status colors (block/warn/ok) are semantic only — never decorate chrome with them.

**The No Purple / No Cream Kit Rule.** Do not introduce purple-indigo SaaS gradients or warm cream + terracotta “editorial farm” kits. Stay in moss, bark, and teal.

## Typography

**Display/Title Font:** Atkinson Hyperlegible (fallback Segoe UI, sans-serif) — loaded weights 400 and 700
**Body Font:** Atkinson Hyperlegible
**Label/Mono Font:** IBM Plex Mono (400/500) for codes, SKUs, lot IDs (`.code`)

**Character:** Hyperlegible body type for barn-to-compliance users; mono for accountable identifiers. Titles are tight and bold, not decorative display faces. The AgroRB parent line is a small tracked eyebrow in Teal Deep — confirmed parent brand chrome from PRODUCT.md / brand sheet (not a decorative kicker). Auth may use the short bilingual slogans from the brand sheet (_Every dose accounted for. Allegedly._ / _Cada dosis contada. Supuestamente._) under the wordmark; Operate shell keeps mark + eyebrow + wordmark only.

### Hierarchy

- **Display** (700, `text-5xl`→`text-6xl` ≈ 3–3.75rem, line-height ~0.92): Auth/login brand hero only (`LoginClient`).
- **Headline** (700, `text-3xl` ≈ 1.875rem, tracking-tight): Module and help page headings (`ModuleTitle`, help surfaces).
- **Title** (700, ~1.65rem, line-height 1.1, tracking -0.02em): Shell brand wordmark and compact page titles (`.vp-title` / sidebar `h1`).
- **Body** (400, 1rem, line-height 1.45, tracking 0.005em): Default UI copy and forms.
- **Label** (500–600, ~0.6875–0.75rem; uppercase + wide tracking for nav groups / AgroRB eyebrow at 11px / 0.2em): Eyebrows, badges, table meta. Status chips (`.vp-badge-warn`) use 600 / `0.6875rem` / `0.03em` tracking in sentence case for bilingual length.
- **Mono** (400–500, ~0.875rem): Codes and technical identifiers only (`.code` — typeface + tracking; no invented chip chrome).

### Named Rules

**The Code is Mono Rule.** Product codes, lot codes, and SKUs use IBM Plex Mono (`.code`). Do not style prose in mono.

## Layout

Operate-mode workbench: sticky bark header + sticky sidebar. The expanded rail is 260px; the collapsed icon rail is 72px. Main content sits in a moss paper channel (`.vp-main-channel`): max width 96rem (112rem from 100rem viewport up) so tables and intake grids use wide screens; about 1.6rem padding, a soft teal-tinted border, and a radius just under 8px. Inside that channel, page titles/ledes stay `max-w-3xl` and copy padding scales `1rem → 2rem → 2.5rem`. Forms often use a two-column grid from the small breakpoint up. Panels use about 1.1rem padding. Mobile uses a drawer plus a floating menu control. Prefer one job per section. Auth keeps the same moss ground and Wink lockup in a quieter split composition — still Calm Workshop, not a separate marketing world.

### Named Rules

**The Working Location Rule.** Site → barn → pen → bin context lives in the shell; page content assumes that scope rather than re-stating the whole hierarchy.

## Elevation & Depth

**Soft-layered:** Resting surfaces are mostly tonal (ground wash → surface panels). Soft shadow (`--shadow-soft`) on panels and lists that sit outside the main channel. Inside `.vp-main-channel`, those same panels drop their shadow and sit flat on the paper so the channel is the only card. Lift shadow (`--shadow-lift`) appears on hover tiles, the mobile drawer, and detail dialogs. The header uses a deeper ink bar shadow. Depth is feedback, not decoration.

### Shadow Vocabulary

- **Soft** (`0 1px 0 rgba(18,28,24,0.04), 0 8px 24px -12px rgba(18,28,24,0.18)`): Panels, lists at rest.
- **Lift** (`0 1px 0 rgba(18,28,24,0.05), 0 12px 28px -10px rgba(18,28,24,0.22)`): Hover tiles, elevated drawers.
- **Focus glow** (`0 0 0 3px` via `--teal-glow`): Focused inputs (alongside teal border).

### Named Rules

**The Lift-On-Intent Rule.** Stronger shadows appear when the user can act (hover tile, open drawer), not on every static card.

## Shapes

Tight, slightly squared corners: **2px** inputs/buttons (`.vp-btn-*`, fields), **4px** panels/lists (`.vp-panel`, `.vp-list`), **8px** large mobile overlays only. Borders are 1px line mixes — no heavy outlines. Prefer geometric icon buttons (`rounded-sm`) over pill chrome; circular treatments appear only on rare chrome (header back, help “?”).

### Named Rules

**The Tight Corner Rule.** Default to 2–4px. Do not default to `rounded-full` pills for primary actions.

## Components

Component philosophy: **tactile and quick** — short press feedback (`translateY(1px)`), teal-soft hover washes, clear disabled opacity; never sluggish. Shared primitives live as `.vp-*` classes in `globals.css`; shell chrome is `WorkbenchShell`.

### Buttons

- **Shape:** 2px radius.
- **Primary, workbench** (`.vp-btn-primary`, `main button[type="submit"]`): Bark ink vertical gradient with a hairline of Teal Deep in the top stop, raised-surface text, weight 600, inset highlight. Hover brightens slightly; active steps down 1px. Teal is not the fill.
- **Primary, auth** (`.login-primary`): Solid Working Teal, raised-surface text, weight 600, full width of the auth column. Hover moves to Teal Deep.
- **Ghost / bordered**: Raised surface wash; hover → teal-soft + teal-tinted border. Nav account actions (switch organization, sign out) are this ghost, paired in two equal columns with a 16px stroke icon above the label.
- **Text/link actions** (`button.underline`): Thicker underline on hover; opacity dip — for approve/revoke-style actions.
- **Hover / Focus / Active:** Brightness or teal wash; `:focus-visible` 2px teal outline offset 2px; active nudges down 1px.
- **AI assist votes** (`.vp-ai-vote-btn`): Stroke thumb icons (no emoji). Helpful = Working Teal / teal-soft; not helpful = warn / warn-soft. Grouped in `.vp-ai-vote-group`; `aria-pressed` drives the selected wash + short settle motion (~280ms). Down-vote reason draft uses `.vp-ai-feedback-draft` (warn-soft panel, slide-in). Honor `prefers-reduced-motion`.
- **AI near-match chips** (`.vp-ai-near` in `.vp-ai-near-group`): Operator picks a similar catalog product for an AI line. Rest = muted bordered chip; `aria-pressed="true"` = Teal Soft wash + Teal Deep ink + stroke check (`ApproveIcon`) + settle motion (~220–280ms). Unselected siblings dim + slight grayscale when a choice exists (`data-has-selection`); still clickable to change. Choosing a similar product clears the warn “Pending product” badge and shows `.vp-ai-catalog-linked` (resolve entrance). Focus ring and 1px active press match workbench ghosts. Selection is optimistic and must survive import state transitions (clear only on new `result.id`).

### Cards / Containers

- **Corner:** 4px (`.vp-panel`, `.vp-list`).
- **Background:** Raised→surface gradient on panels; flat raised on lists.
- **Shadow:** Soft at rest; lift on `.vp-tile-link:hover`.
- **Border:** Line mixed slightly toward ink.
- **Tiles:** Clickable panels replace gradient on hover with teal-soft mix (background-color utilities alone are insufficient).
- **Warn callout** (`.vp-callout-warn`): Soft warn wash + warn-tinted border for in-progress / caution copy; pair with `.vp-inline-warn` when only the ink should tint.
- **AI assist panel** (`.vp-ai-assist-panel`): Soft teal-tinted paper inside receipt intake for classification suggestions; not a nested card stack. Voted lines tint teal-soft (up) or warn-soft (down).

### Chips / Status badges

- **Warn badge** (`.vp-badge-warn`): Compact Label-role chip — warn-soft fill, warn ink, warn/line mixed border, 2px radius, `0.6875rem` / weight 600 / `0.03em` tracking. Used for caution flags in dense lists (e.g. receipt AI “pending product”).
- **Decision badge** (`.vp-badge-decision`): Mono code chip for compliance decision IDs (e.g. `DEC-RI-5`) — ink/warn mix on raised wash, normal tracking. Do not reuse `.vp-badge-warn` for decision codes so caution actions stay visually distinct from regulated-review markers.
- **Segment controls** (Balance Y-scale `.vp-balance-history__scale`, zoom `.vp-balance-history__zoom-btn`; Insights filter chips `.vp-insights-filters__chip`): Inset teal-soft tray; idle = muted ink; selected/`data-active` = solid Working Teal + raised-surface text. Same press language as ghosts (1px active).
- **Neutral meta chips:** Line border + raised/muted text for kind labels and parser-miss flags — not status color.
- **Do not** style status with Tailwind `amber-*` / `yellow-*` utilities; use `--warn` / `--warn-soft`.

### Inputs / Fields

- **Style:** 2px radius, line border, raised fill (`.vp-input` / main form controls).
- **Hover:** Line strong.
- **Focus:** Teal border + 3px teal glow; outline none (custom ring).
- **Labels:** `.vp-field` stack with 1.5 gap; optional “?” help affordance beside the label (`FormField`).

### Brand mark

- **Wink mark:** Working Teal (`#1a5f58`) rounded square with off-white (`#f4f7f3`) medical cross whose lower arm dissolves into short bars — dose accounted for. Source: `public/brand/wink-mark.png`; size ladder in `public/icons/icon-{16…512}.png`; `public/favicon.ico` (16/32/48); App Router `app/icon.png` + `app/apple-icon.png`; `public/apple-touch-icon.png`. Collapsed nav rail uses the mark alone.
- **Horizontal lockups (locale):** Operate nav uses `.vp-brand-lockup` images — `public/brand/lockup-horizontal-en.png` (`en_US`) and `lockup-horizontal-es.png` (`es_LATAM`) — mark + AgroRB + VetPharma Track + bilingual slogan from the brand sheet. Auth may still use mark + live type + `brandSlogan`. Dark reference lockup: `lockup-horizontal.png`. Sheet: `docs/brand/vetpharma-track-wink-sheet.png`.
- **Usage:** Do not recolor, outline, or drop shadow the mark or lockups; do not invent alternate glyphs.

### Navigation

- **Sidebar:** Teal-soft wash over raised surface, with a 3px Working Teal inset on the leading edge. Expanded state shows the locale horizontal lockup; collapsed state shows the Wink mark alone. Active item is solid Working Teal, white label, inset Teal Deep ring. Idle items hover to a teal-soft wash. Icons are 1.75px round-cap strokes in `currentColor`.
- **Header:** Bark Ink bar, surface-raised text; working-location crumbs + global search on dark chrome.
- **Mobile:** Floating control + rounded-lg drawer with lift shadow.

### Signature: Balance history (Insights)

- **Surface:** `.vp-balance-history` panel — divergent center-zero plot (supply up / burn down) with Y-scale segment control (Totals / % baseline / PoP Δ / PoP % / Log) and magnify + height-resize tools.
- **Series:** Ordered hatch in Teal Deep, received solid Chart Amber, consumed Chart Hot; alert tips/marks for spikes, under-consumption, and overdue gaps. Normal burn band (−75% to −125%) only on `% baseline`.
- **Interaction:** Scrub/pin drives sibling reports; zoom windows a contiguous period strip (≥12 bars); drag the bottom grip to resize plot height (220–720px). When zoomed scrub moves the window, the pan layer FLIP-settles (~240ms) and the leading edge brightens so the chart reads as following the pointer.
- **Motion budget:** Scale remorph ~420ms; alert marks ~220–280ms; pan sheen ~280ms; honor `prefers-reduced-motion` (instant snap, keep edge tint).

### Signature: Insights filter / deep analyze

- **Filter bar** (`.vp-insights-filters`): Fieldset groups on the moss channel — legends as Label-role teal-deep eyebrows; chip trays match Balance segment controls.
- **Deep analyze** (`.vp-insights-action--deep` / `--analyzing`): Quiet ghost at rest; while busy, teal sheen + bar pulse. Failure/blocked states retint via `--vp-deep-accent` (teal / block / warn / ok) — status ink, not a second brand.

### Signature: Insights KPI strip

- **Surface:** `.vp-insight-kpi-grid` — responsive grid (1 → 2 → 3 columns from 640px / 1024px). Used on Overview (pressure row + flow row), Purchasing, Stock, Waste, Expiry. Implemented in `InsightsKpis.tsx` + `globals.css`.
- **Card** (`.vp-insight-kpi`): Tonal panel with **2px top accent** (`::before`) keyed by `data-tone`: `neutral` (teal flow/spend), `ok`, `excess`, `warn`, `risk`. Borders and soft washes use semantic tokens — not generic gray slabs.
- **Hierarchy:** Label (uppercase Label role) → value (bold tabular) → optional delta (arrows + `data-dir` for color) → detail line. Mini **spark** (`.vp-insight-kpi__spark`) when series length ≥ 2; stroke draw-in on load.
- **Delta color:** Favorable spend **down** → ok green; spend **up** on neutral/ok cards → warn-tinted muted; waste/warn **up** → block. Direction is never color-only — glyphs carry the sign.
- **Motion:** Grid children stagger in (`--vp-kpi-i` × ~48ms, ~340ms ease-out confident). Spark path draws after card (~520ms). Fine-pointer hover: 1px lift + soft ink shadow. **`prefers-reduced-motion`:** instant cards, full spark, no hover travel; **print:** no entrance animation.
- **Overview pairing:** `.vp-insights-overview` stacks **pressure** strip (`stock-out` / `at-risk` / `excess`) above **flow** strip (received, consumed, waste, turnover). Attention chips (`.vp-insights-attention`) precede pressure when counts warrant.

### Signature: Prefs table (workbench standard)

- **Chrome:** `PrefsTablePanel` + `PrefsTable` (`modules/frontend/src/components/table-prefs/`). Title, description, table prefs control, optional refresh — shared across Suppliers, Insights purchase lines, Balance detail, Procurement.
- **Paper:** `.vp-prefs-*` uses teal-tinted stripe hover (`--vp-prefs-hover`) on moss channel; sort headers + column filters when `dataType` is set (text, number, select, product tags).
- **Tags filter:** `productTagsFilterColumn` — filter-only column (often hidden by default) joining catalog tags to rows by `item_id`.

### Signature: Detail dialog / help target

- **DetailDialog:** Raised surface, sticky title row with soft teal chrome, max-width ~lg (`max-w-lg`), **8px** radius + lift shadow; close control is a small bordered ghost, not a text-link.
- **Help target:** Left teal bar accent + fade-in when section is `:target` (`.vp-help-section`).
- **Page enter:** `.vp-page` fades in over 280ms (distinct from 140–160ms control feedback).

## Do's and Don'ts

### Do:

- **Do** keep Working Teal as the sole brand accent for wayfinding, focus, and sign-in, and use bark ink for workbench primary submits.
- **Do** use Atkinson Hyperlegible for UI copy and IBM Plex Mono for codes.
- **Do** give hover/focus/active feedback within ~140–160ms; honor `prefers-reduced-motion`.
- **Do** use soft/lift shadows as intent feedback, not as default decoration on every box.
- **Do** keep radii tight (2–4px) for controls and panels.
- **Do** brand with the Wink mark + AgroRB eyebrow + VetPharma Track wordmark from `public/brand/` / favicon assets.
- **Do** keep mark fill at Working Teal; pair with Atkinson Hyperlegible wordmark (do not rasterize locale text when live type works).
- **Do** use `.vp-badge-warn` / `.vp-callout-warn` for caution status — semantic warn tokens only. Use `.vp-badge-decision` for decision codes (DEC-RI-\*), not the warn chip.
- **Do** use stroke thumb icons for AI assist votes (`.vp-ai-vote-btn`); teal = helpful, warn = not helpful.
- **Do** let `.vp-main-channel` grow on wide screens (96rem / 112rem) while keeping titles at `max-w-3xl`.
- **Do** keep Balance history series on `--bh-ordered` / `--bh-received` / `--bh-consumed` (Teal Deep / Chart Amber / Chart Hot); pan and remorph motion must remain interruptible and reduced-motion safe.
- **Do** use `InsightKpiGrid` with `data-tone` on `.vp-insight-kpi` for Insights summary strips; keep period deltas on `data-dir`, not color alone.
- **Do** use `PrefsTablePanel` + `PrefsTable` for dense operable tables instead of hand-rolled `<table>` + one-off prefs.

### Don't:

- **Don't** introduce purple-indigo or cream+terracotta “AI farm” aesthetics.
- **Don't** use large pill (`rounded-full`) primary buttons or multi-layer neon glows.
- **Don't** invent alternate logo glyphs or invent external customers / testimonials.
- **Don't** recolor, stroke, or shadow the Wink mark; don't use the horizontal lockup where live bilingual type is required.
- **Don't** make status colors (block/warn/ok) or chart series colors into decorative theme accents.
- **Don't** use raw Tailwind amber/yellow for caution UI when warn tokens exist; don't swap Chart Amber into warn chips.
- **Don't** use emoji as vote (or other) icons when stroke SVGs exist in the icon set.
- **Don't** skip visible `:focus-visible` — WCAG 2.2 AA is a product commitment.
- **Don't** ship Insights summary metrics as unstyled flat tables when the KPI strip pattern exists; don't animate KPI grids without a reduced-motion and print fallback.
