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

## Deploy

| Script      | Path                                                             | What it does                                                               |
| ----------- | ---------------------------------------------------------------- | -------------------------------------------------------------------------- |
| Local / dev | [`deploy/scripts/deploy-dev.sh`](deploy/scripts/deploy-dev.sh)   | Starts the full stack with Docker Compose (`compose.yaml`)                 |
| Lab Helm    | [`deploy/scripts/deploy-helm.sh`](deploy/scripts/deploy-helm.sh) | Dispatches a Helm upgrade/template to the Papita hub (no local kubeconfig) |

Chart + values: [`deploy/helm/piggies-vetpharma`](deploy/helm/piggies-vetpharma). Manifest: [`.papita/helm.yaml`](.papita/helm.yaml). Architecture: [`docs/multi-repo-helm-deploy.md`](docs/multi-repo-helm-deploy.md). CI overview: [`.github/CI.md`](.github/CI.md).

### Local / dev (`deploy-dev.sh`)

Requires Docker Compose V2. Brings up postgres, migrate, API, workers, and frontend, then waits until the API and frontend respond.

**USAGE**

```bash
./deploy/scripts/deploy-dev.sh              # up (default)
./deploy/scripts/deploy-dev.sh up --build   # start and rebuild images
./deploy/scripts/deploy-dev.sh down         # stop and remove containers
./deploy/scripts/deploy-dev.sh restart      # recreate services
./deploy/scripts/deploy-dev.sh status       # compose ps
./deploy/scripts/deploy-dev.sh logs [svc]   # follow logs (optional service)
./deploy/scripts/deploy-dev.sh wait         # wait until api + frontend are healthy
./deploy/scripts/deploy-dev.sh --help
```

| Env              | Default        | Meaning                       |
| ---------------- | -------------- | ----------------------------- |
| `COMPOSE_FILE`   | `compose.yaml` | Compose file path             |
| `WAIT_TIMEOUT_S` | `180`          | Health wait timeout (seconds) |

After `up`: API at http://127.0.0.1:8000 · Frontend at http://127.0.0.1:3000 · Postgres at `localhost:5432` (`piggies` / `piggies` / `piggies`).

### Lab Helm (`deploy-helm.sh`)

This repo does **not** run `helm upgrade` locally. The script sends a `repository_dispatch` to the Papita hub (`Elmorralito/papita-terraform-proxmox-lab`), which clones the chart at `--ref` and upgrades the lab release. Requires the `gh` CLI and `PAPITA_HUB_DISPATCH_TOKEN` (or `GH_TOKEN` with dispatch rights). A leading `v` on image tags is stripped (`v1.0.0` → `1.0.0`).

**USAGE**

```bash
export PAPITA_HUB_DISPATCH_TOKEN=…   # GitHub PAT / fine-grained token that can dispatch the hub

./deploy/scripts/deploy-helm.sh --image-tag 1.0.0
./deploy/scripts/deploy-helm.sh --image-tag 1.0.0 --ref v1.0.0
./deploy/scripts/deploy-helm.sh --image-tag 1.0.0 --event papita-helm-template
./deploy/scripts/deploy-helm.sh --image-tag 1.0.0 --dry-run
./deploy/scripts/deploy-helm.sh --help
```

| Flag          | Required | Meaning                                                                     |
| ------------- | -------- | --------------------------------------------------------------------------- |
| `--image-tag` | yes      | GHCR semver tag for backend + frontend (e.g. `1.0.0`)                       |
| `--ref`       | no       | Chart source branch/tag/SHA (default: `GITHUB_SHA` or `git rev-parse HEAD`) |
| `--event`     | no       | `papita-helm-upgrade` (default) or `papita-helm-template`                   |
| `--client-id` | no       | Hub client id (default: `piggies-vetpharma-track`)                          |
| `--hub-repo`  | no       | Hub repository (default: `Elmorralito/papita-terraform-proxmox-lab`)        |
| `--dry-run`   | no       | Print payload only; skip dispatch (no token needed)                         |

| Env                         | Default                                    | Meaning                                    |
| --------------------------- | ------------------------------------------ | ------------------------------------------ |
| `PAPITA_HUB_DISPATCH_TOKEN` | —                                          | Required for real dispatch (or `GH_TOKEN`) |
| `PAPITA_CLIENT_ID`          | `piggies-vetpharma-track`                  | Hub client id                              |
| `PAPITA_HUB_REPO`           | `Elmorralito/papita-terraform-proxmox-lab` | Hub repo for dispatch                      |
| `GITHUB_REPOSITORY`         | from `gh`                                  | Client repo name (`owner/name`)            |
| `GITHUB_SHA`                | —                                          | Fallback ref when `--ref` is omitted       |

Same path from CI: Actions → **papita-helm-deploy** (`workflow_dispatch`), which runs this script.
