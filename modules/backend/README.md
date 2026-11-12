# piggies-vetpharma-track-backend

Isolated FastAPI package for **piggies_vetpharma_track**. Import name: `piggies_vetpharma_track`.

Layout matches the save-ma-money module pattern (`modules/<name>/{src,tests,pyproject.toml}`).

```text
modules/backend/
├── alembic.ini
├── alembic/
├── pyproject.toml
├── LICENSE
├── README.md
├── src/piggies_vetpharma_track/
└── tests/
```

Workspace install from the repo root:

```bash
poetry install --with dev
poetry run pytest
```

Apply schema migrations (requires `DATABASE_URL`):

```bash
cd modules/backend
DATABASE_URL=postgresql+psycopg://… poetry run alembic upgrade head
```

Bootstrap a tenant with minimum setup (known roles + standard UoM catalog),
optionally with the first admin user:

```bash
DATABASE_URL=postgresql+psycopg://… \
  python3 utils/bootstrap_tenant.py --slug demo --name Demo \
  --admin-email admin@demo.test --admin-password '…'
```

Copy [`.env.example`](../../.env.example) for local secrets (`JWT_SECRET_KEY` must be ≥32 characters).

Auth endpoints (FR-1.2):

- `POST /api/v1/auth/token` — issue a signed JWT from tenant slug + email + password
- `GET /api/v1/auth/me` — return tenant/user/role context from a valid `Authorization: Bearer` token

Install this package alone (editable from the workspace root is preferred):

```bash
poetry install --with dev
```

## Insights (Phase 2)

Management reads under `/api/v1/insights/{overview,purchasing,stock,waste,expiry}` (plus `/purchasing/monthly`). Shared query parameters: `site_id`, `barn_id`, `stage_id`, `item_class`, `item_id`, `reference_product_id`, `supplier_id` (repeatable), `from` / `to`, `bucket`, `group_by`, and optional `currency`. Admin: `/api/v1/insights/settings`, `/settings/overrides`, `/scope/{user_id}`. Consumption tracking: `/api/v1/consumption-tracking` and `/summary`.

Figures are derived at request time from ledger, PO, lot, and policy facts (no KPI tables). Money is omitted without `insights.cost.view` / when `insights_cost_enabled` is off, grouped by currency (never summed across), and filterable with `currency=`. OpenAPI contract: `tests/contracts/openapi.v1.json`. Design: [`docs/ops-dashboard-strategy.md`](../../docs/ops-dashboard-strategy.md). Latency: [`docs/slo.md`](../../docs/slo.md). Architecture surface: [`docs/architecture.md`](../../docs/architecture.md).

Opt-in latency fixture (large):

```bash
INSIGHTS_BENCHMARK=1 poetry run pytest modules/backend/tests/persistence/test_insights_benchmark.py -s --no-cov
```

Product ontology: [`docs/context.md`](../../docs/context.md). Delivery: [`docs/strategy.md`](../../docs/strategy.md).
