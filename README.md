# piggies_vetpharma_track

Standalone veterinary and farm-supply inventory for pig breeding and grow-finish operations (VetPharma Track).

| Module   | Path                                   | Role                                           |
| -------- | -------------------------------------- | ---------------------------------------------- |
| Backend  | [`modules/backend`](modules/backend)   | Hexagonal FastAPI + PostgreSQL API             |
| Frontend | [`modules/frontend`](modules/frontend) | Next.js App Router ops workbench (BFF session) |

Product ontology: [`docs/context.md`](docs/context.md) · Delivery: [`docs/strategy.md`](docs/strategy.md). Board: [Project 3, view 1](https://github.com/users/Elmorralito/projects/3/views/1).

## Backend

```bash
poetry install --with dev
poetry run pytest
```

## Frontend

```bash
cd modules/frontend
cp .env.example .env.local   # set API_ORIGIN
npm install
npm run dev
```

The browser talks only to Next.js. The BFF stores the JWT in an httpOnly cookie and proxies `/api/v1/*` with `Idempotency-Key` on mutations.
