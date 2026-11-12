# VetPharma Track — Frontend

Next.js App Router workbench for the VetPharma Track inventory API.

## Stack

- Next.js 15 (App Router) + TypeScript + Tailwind CSS 4
- Same-origin BFF: JWT stored only in an httpOnly `SameSite=Strict` cookie
- Browser never sees the access token; `/api/proxy/*` attaches `Authorization`, `Idempotency-Key`, and `X-Correlation-ID`

## Setup

```bash
cd modules/frontend
cp .env.example .env.local
# edit API_ORIGIN to your FastAPI base (e.g. http://127.0.0.1:8000)
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). Sign in with `tenant_slug` + email + password against a running backend.

## Scripts

| Script              | Purpose                             |
| ------------------- | ----------------------------------- |
| `npm run dev`       | Local development                   |
| `npm run build`     | Production build                    |
| `npm run start`     | Serve production build              |
| `npm run lint`      | ESLint                              |
| `npm run typecheck` | `tsc --noEmit`                      |
| `npm run test:e2e`  | Playwright smoke (optional backend) |

## Security notes

- Do not put JWTs in `localStorage` or client state.
- Nav visibility uses `site_role_grants` for **display only**; mutations still fail closed on API 403.
- State-changing proxy calls require a client-supplied or generated `Idempotency-Key` (one key per user submit).
- Responses send CSP, `X-Content-Type-Options`, and related headers via `next.config.ts`.

## Insights workbench

Routes under `src/app/(app)/insights/` (overview, purchasing, stock, waste, expiry, balance, monthly) call `/api/v1/insights/*` through the BFF. Backend Phase 2 accepts shared filters including optional `currency`; wire that into the URL filter bar as Phase 3 UI completes. Design and help drafts: [`docs/ops-dashboard-strategy.md`](../../docs/ops-dashboard-strategy.md), [`docs/ops-dashboard-user-manual-draft.md`](../../docs/ops-dashboard-user-manual-draft.md).

## Product language

See [`docs/context.md`](../../docs/context.md). Stock is ledger-derived; VFDs are never auto-picked; replenishment never auto-approves.
