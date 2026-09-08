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
uv sync --group dev
uv run pytest
```

Apply schema migrations (requires `DATABASE_URL`):

```bash
cd modules/backend
DATABASE_URL=postgresql+psycopg://… uv run alembic upgrade head
```

Copy [`.env.example`](../../.env.example) for local secrets (`JWT_SECRET_KEY` must be ≥32 characters).

Auth endpoints (FR-1.2):

- `POST /v1/auth/token` — issue a signed JWT from tenant slug + email + password
- `GET /v1/auth/me` — return tenant/user/role context from a valid `Authorization: Bearer` token

Install this package alone:

```bash
cd modules/backend
uv sync
```

Product ontology: [`docs/context.md`](../../docs/context.md). Delivery: [`docs/strategy.md`](../../docs/strategy.md).
