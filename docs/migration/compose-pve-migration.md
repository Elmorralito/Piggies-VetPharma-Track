# Piggies on Compose-on-Proxmox — migration analysis and plan

> **Status: proposed** (2026-12-16). Nothing here is implemented. The cross-repo plan this
> follows is `docs/architecture/compose-pve-delivery-plan.md` in papita-project-framework
> ([PR #5](https://github.com/Elmorralito/papita-project-framework/pull/5)); its phases P-1 to P5
> and scenarios S1 to S25 are referenced here by name.

This document replaces **Step 8 (deploy and release)** of
[`papita-framework-adoption.md`](papita-framework-adoption.md). Step 8 was deferred because
`papita-app-lib` lacks Helm features G2 to G5. Moving Piggies to the framework's `compose-pve`
delivery target removes all four blockers instead of waiting for them, and it resolves decision
D8. Decision D10 (real infrastructure identifiers in `deploy/`) is carried out in the new files.

Placeholders, matching the framework plan:

- `CT-PG` (shared Postgres 18), `CT-HATCHET` (shared Hatchet Lite), `CT-RUNNER` (self-hosted CI
  runner), `CT-MON` (monitoring), `edge-a`/`edge-b` (the Caddy edge pair, `edge-gw`) are lab guests.
- `PIGGIES_PROD` and `PIGGIES_PREPROD` are the prod guest and `CT-PREPROD` the preprod guest, and
  also the Hatchet tenant names.
- `<owner>`, `<LAB_DOMAIN>`, `<tailnet>`, `<preprod-host>` and `<object-bucket>` stand for real
  values that stay out of the repo.

## 1. Current state (read from `main`, 2026-12-16)

| Area                                  | Today                                                                                                                                                                                                                                                                                                                          |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Images                                | `piggies-vetpharma-track-backend` (one image; entrypoint roles `api`, `migrate`, `orchestrator-heavy`, `orchestrator-realtime`) and `piggies-vetpharma-track-frontend` (Next.js BFF on `:3000`). Both UID `10001`, published by `docker-release.yml` on tags.                                                                  |
| Release                               | `release.yml` (semantic-release, tag-only version line; see D2).                                                                                                                                                                                                                                                               |
| Prod deploy                           | Argo CD: on a `v*` tag, `docker-release.yml` dispatches `argo-prod-deploy.yml`, which bumps `values.prod.image.yaml` and `release/prod`, then syncs the Argo app (also runnable by hand). ESO `v1beta1` supplies secrets.                                                                                                      |
| Preprod deploy                        | `deploy/scripts/deploy-preprod.sh` runs Helm from a workstation (`--from-local` builds and pushes a dev tag). Exposed through `deploy/preprod/tailscale-https-gw.yaml`.                                                                                                                                                        |
| Chart                                 | Own chart `deploy/helm/piggies-vetpharma` (backend, frontend with PDB, migrate Job, smoke Job, Redis, Postgres StatefulSet for preprod, orchestrator heavy and realtime, legacy outbox and polling workers, ESO, NetworkPolicies, ingress). Checked in CI by `papita-helm.yml`, which calls the lab hub's `reusable-helm.yml`. |
| Prod shape (`values.public.yaml`)     | Frontend 2 replicas plus PDB, backend 2 replicas, Redis, orchestrator heavy and realtime on, barely-ai on, legacy `workerOutbox` and `workers` off.                                                                                                                                                                            |
| Preprod shape (`values.preprod.yaml`) | Single replicas; in-cluster Postgres with **persistence off** (`emptyDir`) until the NFS CSI storage moves, so a pod restart loses preprod data.                                                                                                                                                                               |
| Edge                                  | CloudFront, then an AWS relay, then Tailscale, then the K8s ingress. Public rate limit in `deploy/edge/public-rate-limit.yaml` (180 requests per minute per client).                                                                                                                                                           |
| Framework adoption                    | Steps 0 to 5 merged (#290 to #296); `.papita/helm.yaml` present; Step 8 deferred (D8 open).                                                                                                                                                                                                                                    |

Notes:

- `.papita/helm.yaml` layers `values.lab.yaml` (which enables the legacy `workerOutbox`) and then
  `values.public.yaml` (which disables it), so prod runs without it. The hub's `piggies-prod` Argo
  app uses the same layering (`values.yaml`, `values.lab.yaml`, `values.public.yaml`,
  `values.prod.image.yaml` from `release/prod`), so the Compose overlays leave the outbox worker out.
- `values.preprod.yaml` and `.papita/helm.yaml` still hold real infrastructure identifiers (D10).
  The new Compose files must not copy them.

## 2. Target topology

### 2.1 Mapping from K8s objects

| K8s today                                                        | Compose-on-Proxmox                                                                                                                    |
| ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Deployments (backend, frontend, orchestrator heavy and realtime) | Compose services `api`, `frontend`, `orchestrator-heavy`, `orchestrator-realtime` on one guest                                        |
| Legacy outbox and polling workers                                | Not carried over; the Hatchet workers own those roles                                                                                 |
| migrate Job (hook or sync-wave)                                  | `migrate` service under `profiles: ["migrate"]`, run by the guest reconcile with `docker compose run --rm migrate` before `up --wait` |
| smoke Job (PostSync)                                             | `reusable-http-smoke` after compose-sync                                                                                              |
| Redis Deployment                                                 | `redis:7-alpine`, internal network only, ephemeral                                                                                    |
| Postgres StatefulSet (preprod)                                   | `postgres:18-alpine` service in `CT-PREPROD` with a named local volume (fixes the `emptyDir` data loss)                               |
| ExternalSecrets `v1beta1`                                        | `papita-ssm-sync` writes per-service files under `/run/papita-secrets/` from the same SSM paths                                       |
| NetworkPolicies                                                  | Compose internal networks plus `pve-firewall` security groups on the guest                                                            |
| Frontend PDB and 2 replicas                                      | One guest (C2, decided: one guest at P4; the contract's optional `guests[]` leaves room for two active/active guests)                 |
| Ingress, Tailscale HTTPS gateway                                 | `edge-gw` Caddy routes generated from `ingress[]` in `.papita/compose.yaml`                                                           |
| `deploy/edge/public-rate-limit.yaml`                             | `caddy-ratelimit` at 180 requests per minute per client on `edge-gw`                                                                  |
| Argo continuous drift detection                                  | Scheduled `reusable-compose-drift.yml` (interval, not continuous)                                                                     |

### 2.2 Prod guest (`PIGGIES_PROD`, QEMU VM per C5, `local-lvm`, 4 vCPU, 4 to 6 GiB)

- Services: `frontend` (`:3000`, published on the guest LAN address for `edge-gw` only), `api`
  (`:8000`, internal only), `redis`, `orchestrator-realtime`, `orchestrator-heavy`, `migrate`.
- Hardening per `papita compose check`: numeric non-root `user: "10001"`, `read_only: true`,
  `cap_drop: [ALL]`, `no-new-privileges`, memory limits, healthchecks on every long-running
  service (HTTP for `api` and `frontend`, `redis-cli ping`, Hatchet worker health port for the
  workers), images pinned by digest in `deploy/compose/images.prod.yaml`.
- `tmpfs`: `frontend` gets `/tmp` and `/app/.next/cache`; `api` and the workers get `/tmp`.
- Backing services: Postgres 18 on `CT-PG` (`piggies` database, RLS through `piggies_app`), Hatchet
  on `CT-HATCHET` over TLS (`hatchet-grpc.<LAB_DOMAIN>:443`, a re-issued `PIGGIES_PROD` token),
  S3 `<object-bucket>` (`DOCUMENT_STORE_BACKEND=s3`), Cognito, and optionally `barely-ai-agent`
  (`:8009` Kev, `:8080` FinSentQwen) with the score-head JSON mounted read-only from the bundle.
- Power class `core`: the guest stays on overnight (framework plan section 16).
- Sizing: the guest sizes above come from the framework plan. Recompute them from the
  `values.public.yaml` limits when the overlays are written; Compose drops the second backend and
  frontend replica, since C2 settled on one guest.

### 2.3 Preprod guest (`CT-PREPROD`, `local-lvm`, 2 vCPU, 3 GiB plus about 1 GiB for Hatchet)

- The same app services at one replica, plus the in-guest Postgres 18.
- Hatchet per decision C17 (option A): a guest-local Hatchet Lite with its own Postgres container,
  so crons stop while the guest is off. The `PIGGIES_PREPROD` tenant on `CT-HATCHET` is retired after
  one rehearsal of the shared TLS path in P3.
- Power class `on-demand` (`onboot=0`). Deploying to a stopped guest fails fast (scenario S12);
  starting it stays a human action.

### 2.4 Ingress and trusted hosts

- Prod (`exposure: public`): CloudFront, the AWS relay, Tailscale, then `edge-gw` Caddy checks
  `X-Origin-Verify`, applies the rate limit and proxies to `frontend:3000`. The BFF keeps owning
  `/login`, the `vp_session` cookie (`httpOnly`, `SameSite=Strict`) and the Cognito callbacks; the
  public hostname does not change, so the Cognito and OAuth callback URLs stay as they are.
- Preprod (`exposure: tailnet`): `edge-gw` serves `https://<preprod-host>.<tailnet>` (a Tailscale
  certificate, needed for the Google and GitHub OAuth public-TLD rule) and
  `https://<preprod-host>.<LAB_DOMAIN>` on the LAN, restricted to LAN and tailnet ranges.
- B4 trusted hosts: the BFF calls `API_ORIGIN=http://api:8000`, so the overlays set
  `ENVIRONMENT=preprod|prod` and `ALLOWED_HOSTS='["api","api:8000","127.0.0.1"]'`.

### 2.5 Per-service secrets (keeps today's least privilege)

`papita-ssm-sync` renders `0400` files under `/run/papita-secrets/` from
`/papita/lab/piggies/<env>/*`:

| File                                     | Mounted by                                                      |
| ---------------------------------------- | --------------------------------------------------------------- |
| `app.env`                                | `migrate`, `api`, `orchestrator-realtime`, `orchestrator-heavy` |
| `cognito-invite.env` (`COGNITO_ADMIN_*`) | `orchestrator-realtime` only                                    |
| `oauth-state.env` (`OAUTH_STATE_SECRET`) | `frontend` only                                                 |
| `hatchet.env` (`HATCHET_CLIENT_TOKEN`)   | `api`, `orchestrator-realtime`, `orchestrator-heavy`            |
| `barely-ai.env`                          | `api`, `orchestrator-realtime`, `orchestrator-heavy`            |

### 2.6 Guest firewall

- Ingress: TCP `3000` from the `edge-gw` addresses only; TCP `22` from `CT-RUNNER` (ForceCommand
  reconcile key); metrics from `CT-MON`.
- Egress: TCP `5432` to `CT-PG` (prod only), TCP `443` to `CT-HATCHET` (prod; preprod only for the
  one P3 rehearsal of the shared TLS path), TCP `8009` and
  `8080` to `barely-ai-agent`, TCP `443` to the internet (Cognito, OAuth, S3); other private and
  tailnet ranges blocked.

## 3. Strategy

Principles, inherited from the framework plan: ship the exact live image digests first and release
app changes only after the soak; put new pieces in front of the old stack (strangler); keep K8s warm
until P5; every commit, push, deploy, shared-database change and workflow, `deploy/` or `.papita/`
edit needs an explicit human approval.

### 3.1 Prerequisites outside this repo

1. **P-1** cluster and NAS stabilization passes its gate (framework plan section 13).
2. **P0** framework release with `.papita/compose.yaml`, `papita compose check|render`, the
   reconcile script and the reusable compose workflows. Record its release SHA for the pins.
3. **P1** hub work: `CT-PREPROD` and `PIGGIES_PROD` guests provisioned, the `edge-gw` pair in front
   of the K8s ingress, Hatchet moved to `CT-HATCHET` with TLS and re-issued tokens, SSM paths and
   `papita-ssm-sync` installed.
4. Decisions (made 2026-12-16): C2, one prod guest; C5, the prod guest is a QEMU VM and
   `CT-PREPROD` an LXC; C6, the AWS relay gets two upstreams (hub plan).

### 3.2 PR breakdown in this repo

Each PR gets a `PVT` issue (`{type}/PVT-NNN: [infra] …`) and its own approval.

| #   | PR                   | Contents                                                                                                                                                                                                                                                                | Checks                                                  |
| --- | -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| 1   | Plan (this document) | `docs/migration/compose-pve-migration.md`                                                                                                                                                                                                                               | docs only                                               |
| 2   | Compose contract     | `.papita/compose.yaml`, `deploy/compose/compose.deploy.yaml`, `compose.{preprod,prod}.yaml`, `images.{preprod,prod}.yaml`; `reusable-compose-check` in `ci.yml` alongside `papita-helm.yml`; placeholder-only hosts (D10)                                               | `papita compose check` per env, `papita doctor secrets` |
| 3   | Preprod tooling      | Rewrite `deploy/scripts/deploy-preprod.sh` and `.cursor/skills/preprod-deploy` around `papita compose render` plus the SSH reconcile; `sync-barely-ai-preprod.sh` writes SSM instead of ConfigMaps                                                                      | shellcheck, bash-security, one preprod deploy           |
| 4   | Delivery workflow    | `.github/workflows/deploy.yml` (resolve, `reusable-gitops-promote`, `reusable-compose-sync`, `reusable-http-smoke`); `docker-release.yml` hand-off; `argo-prod-deploy.yml` kept until P5                                                                                | actionlint, a preprod run                               |
| 5   | Prod overlay final   | `ENVIRONMENT`, `ALLOWED_HOSTS`, a single-guest `guests[]` entry (C2), live digests in `images.prod.yaml`                                                                                                                                                                | `papita compose check --env prod`                       |
| 6   | Retire Helm (P5)     | Remove `deploy/helm/`, `argo-prod-deploy.yml`, `papita-helm.yml`, `deploy/preprod/tailscale-https-gw.yaml`, `deploy/edge/public-rate-limit.yaml`, `.papita/helm.yaml`; `papita versions set` (D2); add `compose` to `.papita/project.toml` and run `papita agents sync` | full CI, `papita doctor project`                        |

### 3.3 P3 — preprod cutover

1. Merge PRs 2 to 4 (after the framework release).
2. Restore a prod dump into the guest's Postgres with the mirror procedure in
   [`preprod-environment.md`](../preprod-environment.md) (`piggies_app` grants re-applied after
   restore and after migrate).
3. Deploy to `CT-PREPROD` through `deploy.yml` (or `deploy-preprod.sh --from-local` as break-glass).
4. Run the preprod checklist (section 4), deploy scenarios S1 to S5 and a planned failover drill (S6).
5. Scale the K8s preprod namespace to 0; keep its manifests until P5.

### 3.4 P4 — prod cutover (one window)

1. **Before:** C2, C5 and C6 applied; PR 5 merged; the window announced (sessions live in Redis and
   Redis moves, so every user signs in once more); a fresh `CT-PG` backup with the WAL archive
   verified; Argo auto-sync disabled on the prod app; the live image digests recorded; releases paused.
2. **Deploy** Compose prod with the live digests. Migrate is a no-op at the same version. Smoke
   against the guest's LAN address with the expected `Host` header, bypassing the edge.
3. **Hatchet handover:** start the Compose workers, confirm they register, then scale the K8s
   orchestrator workers to 0 within minutes so crons do not run twice.
4. **Flip** the `edge-gw` upstream from the K8s ingress to `frontend`. Watch for 1 hour: error
   rate, p95 against the baseline, Cognito login, receipt upload, Hatchet throughput.
5. **Prove the pipeline** with the next patch release through `release`, `deploy.yml`, compose-sync
   and smoke (S1).

**No-go or rollback:** smoke failures, p95 over baseline plus 25%, or a failed migration. Flip the
upstream back (the K8s frontend and backend stay scaled up for 24 hours), scale the K8s workers up,
and stop the Compose workers. Rollback stays available until P5 destroys anything.

### 3.5 P5 — soak and retire

A 7 to 14 day soak with the K8s deployments at 0 and the K8s VMs powered off but not destroyed, a
restore drill and a failover drill. Then PR 6 here, and the hub retires the Argo apps, ESO and the
K8s stack in its own approved PRs.

## 4. Verification

- **CI:** `papita compose check` for each env, `papita doctor secrets`, the existing backend,
  frontend and architecture tests.
- **Preprod checklist:**
  - every login provider (password, Cognito, Google, GitHub, API token);
  - a 10 MiB receipt PDF upload, a PO attachment, insights and downloads;
  - Hatchet heavy and realtime jobs, and barely-ai parity (`barely_ai_parity_check.py`);
  - `alembic current` equals head after the dump restore.
- **Prod:** smoke through CloudFront, one hour of watching, then the first real release through the
  new pipeline.

## 5. Risks

| Risk                                                                                                                                                         | Mitigation                                                                                              |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------- |
| One guest replaces 2 frontend and 2 backend replicas; on `local-lvm` a node loss is an outage until the node returns or a replacement guest is deployed (S6) | C2 keeps one guest; measure the recovery in the failover drill and revisit two guests if it is too long |
| Crons run twice during the Hatchet handover                                                                                                                  | Scale the K8s workers to 0 within minutes of the Compose workers registering                            |
| A migration the previous code cannot read breaks rollback (S3, S4)                                                                                           | Keep the expand/contract rule; review non-transactional migrations by hand                              |
| Everyone is signed out once at the prod flip                                                                                                                 | Announce the window                                                                                     |
| Real identifiers leak into the new files                                                                                                                     | Placeholders only; `papita doctor secrets` in CI (D10)                                                  |
| Drift is detected on a schedule, not continuously                                                                                                            | `reusable-compose-drift.yml`; deploys only through the gated workflow                                   |

## 6. Open questions

- **Q1 (resolved).** The hub's `piggies-prod` Argo app layers `values.lab.yaml` then
  `values.public.yaml`, so the legacy `workerOutbox` is off in prod and stays out of the overlays.
- **Q2 (resolved).** C2, C5 and C6 were decided on 2026-12-16 (section 3.1, prerequisite 4); PR 5
  lists one guest.
- **Q3 (resolved).** `barely-ai-agent` accepts its APIs (`8080` and `8009`) and SSH from the lab
  LAN and the tailnet only (host config in papita-proxmox-lab,
  `deploy/setup/misc/barely-ai/README.md`). Guests on the LAN bridge reach it; a guest on an
  isolated VLAN would need a rule on that host.
- **Q4 (resolved).** The guest-local preprod Hatchet does not need the framework's Hatchet adapter:
  Piggies builds `Hatchet()` from `HATCHET_CLIENT_*` in
  `infrastructure/orchestrator/{insights_jobs,receipt_extract,realtime}.py`, so the deferred
  plaintext rule (framework plan section 17.6) does not block P3.
- **Q5 (resolved).** Step 8 and D8 in `papita-framework-adoption.md` point at this document through
  the adoption handoff ([#297](https://github.com/Elmorralito/Piggies-VetPharma-Track/pull/297)).
