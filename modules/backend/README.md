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

Product ontology: [`docs/context.md`](../../docs/context.md). Delivery: [`docs/strategy.md`](../../docs/strategy.md).
