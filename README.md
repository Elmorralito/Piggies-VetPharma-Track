# piggies_vetpharma_track

Yes, it is an inventory app for pig farms. No, a spreadsheet would not have been fine.

<p align="center">
  <img
    src="docs/brand/vetpharma-track-wall-street-paranoia.jpg"
    alt="Piggies VetPharma Track: Wall Street Paranoia for Pig Barns — append-only ledger, no writable balances, VFD compliance, and a barn full of opinions"
    width="720"
  />
</p>

## What this actually is

**VetPharma Track** keeps count of the drugs, vaccines, feed additives and supplies that flow through pig breeding and grow-finish operations, and it does so in a way that makes the usual spreadsheet crimes impossible:

- **Stock is never a number you edit.** Every movement is a row in an append-only, signed ledger; on-hand quantity is `SUM(quantity)`, so there is no "someone fixed it by hand" story to tell the auditor.
- **FEFO is a tenant setting, not a habit.** With it on, consumption allocates the earliest-expiring lot under a row lock; with it off, you name the lot explicitly. Nobody "just grabs one from the back".
- **Prescription drugs need a prescription.** VFD-controlled products cannot leave a bin without a valid veterinary directive attached. Shocking, we know.
- **Tenants cannot see each other.** Composite `(tenant_id, id)` keys, composite foreign keys and Postgres row-level security, so a bad `WHERE` clause leaks nothing.
- **Roles live in the database, not in the token.** Site-scoped grants are read live on every request; a stale JWT does not buy you anything.
- **Everything has an author, a timestamp, and a tombstone.** The header search understands `author:me`, `created:>=2024-01-01` and `deleted:true`, scoped to what you are actually allowed to see.

Two deployable pieces, one repo:

| Module   | Path                                   | Role                                                                    |
| -------- | -------------------------------------- | ----------------------------------------------------------------------- |
| Backend  | [`modules/backend`](modules/backend)   | Hexagonal FastAPI + SQLAlchemy 2.0 + Alembic on PostgreSQL              |
| Frontend | [`modules/frontend`](modules/frontend) | Next.js App Router workbench; a BFF holds the JWT in an httpOnly cookie |

The browser only ever talks to Next.js. The BFF proxies `/api/v1/*` and stamps an `Idempotency-Key` on every mutation, because retries happen and double-dispensing antibiotics is frowned upon.

## Run it

```bash
./deploy/scripts/deploy-dev.sh up --build   # whole stack via Docker Compose
```

API on `127.0.0.1:8000`, frontend on `127.0.0.1:3000`. Per-module setup, env files and test commands are in each module's README below. Lab deploys are not done from your laptop; `./deploy/scripts/deploy-helm.sh --help` explains why.

## Read before you touch anything

| Document                                                                             | Why you would open it                                                             |
| ------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------- |
| [`docs/architecture.md`](docs/architecture.md)                                       | The structural map: processes, layers, tenancy, the ledger, the workbench, ops    |
| [`docs/context.md`](docs/context.md)                                                 | Domain vocabulary, functional requirements and the invariants you must not break  |
| [`docs/erd.md`](docs/erd.md)                                                         | Physical tables, keys and the migration revisions that created them               |
| [`docs/strategy.md`](docs/strategy.md)                                               | Milestone order and the architecture rules the code review will quote at you      |
| [`docs/github-backlog.md`](docs/github-backlog.md)                                   | Requirement IDs (`FR-*` / `NFR-*`) and how they map to issues on the board        |
| [`docs/slo.md`](docs/slo.md)                                                         | Availability and latency targets, error budget (incl. Insights reads)             |
| [`docs/ops-dashboard-strategy.md`](docs/ops-dashboard-strategy.md)                   | Insights / Panel KPIs, scope, settings, phasing (#146 Phase 1, #147 Phase 2)      |
| [`docs/ops-dashboard-user-manual-draft.md`](docs/ops-dashboard-user-manual-draft.md) | EN + es_LATAM help drafts for Insights (land with UI, not ahead of it)            |
| [`docs/horizontal-scaling.md`](docs/horizontal-scaling.md)                           | What happens when there is more than one API worker or job runner                 |
| [`docs/multi-repo-helm-deploy.md`](docs/multi-repo-helm-deploy.md)                   | How the lab cluster gets upgraded without this repo ever holding a kubeconfig     |
| [`docs/MIGRATION-STATE.md`](docs/MIGRATION-STATE.md)                                 | Live Argo CD & `k8s-ha` topology migration state (prod, preprod, chart readiness) |
| [`modules/backend/README.md`](modules/backend/README.md)                             | Backend package layout, local setup, test and migration commands                  |
| [`modules/frontend/README.md`](modules/frontend/README.md)                           | Frontend stack, env vars, BFF session model                                       |
| [`deploy/helm/piggies-vetpharma/README.md`](deploy/helm/piggies-vetpharma/README.md) | Umbrella chart values                                                             |
| [`.github/CI.md`](.github/CI.md)                                                     | Workflows, pre-commit hooks and the deploy scripts in one table                   |

Work is tracked on [Project 3, view 1](https://github.com/users/Elmorralito/projects/3/views/1).
