# Pre-prod environment (private, PVE + Tailscale only)

**Status (`2026-12-06`):** **Degraded / intentionally left down** during `k8s-ha` Phase 0 topology migration (`emptyDir` Postgres wiped during drain, partial Dec 4 dump restore, `backend` `0/1` `503`). See **[MIGRATION-STATE.md](./MIGRATION-STATE.md)** before bringing preprod back up or attaching Argo CD.
**Chart:** `deploy/helm/piggies-vetpharma` + `values.preprod.yaml` · **Deploy:** `deploy/scripts/deploy-preprod.sh` · **Agent entrypoint:** `.agents/skills/preprod-deploy/scripts/deploy-preprod.sh` (skill: `.agents/skills/preprod-deploy`)

> **Pre-prod is deployed locally, never by CI.** It exists for rapid development and near-prod (UAT)
> testing, so there is no workflow, hub dispatch or manifest for it. The script uses _your_ kubeconfig,
> refuses to run when a CI environment is detected, and can only target the pre-prod namespace.

Pre-prod runs the full prod feature set at reduced scale in the same `k8s-ha` cluster, in its own
namespace `piggies-vetpharma-preprod`, with its own Postgres and Redis. It is never published to the
internet and is reachable only from the PVE/k8s LAN and the tailnet.

## What pre-prod runs

| Component                | Pre-prod                           | Prod chart today              |
| ------------------------ | ---------------------------------- | ----------------------------- |
| frontend (Next BFF)      | 1 replica, 50m/128Mi               | 1 replica, no limits          |
| backend (API)            | 1 replica, 100m/256Mi              | 1 replica, no limits          |
| Redis (sessions)         | in-cluster, 1 replica              | in-cluster, 1 replica         |
| PostgreSQL               | **in-cluster StatefulSet + PVC**   | external misc-core LXC        |
| worker `outbox`          | on                                 | on                            |
| worker `projector`       | **on**                             | **not deployed by the chart** |
| worker `scans`           | **on**                             | **not deployed by the chart** |
| worker `receipt-extract` | **on**                             | **on** (`values.public.yaml`) |
| migrate Job (alembic)    | on (post-install on first install) | on (pre-install/pre-upgrade)  |

> Projector and scans stay off in prod (`enabled: false` by default). Receipt extraction is on via
> `values.public.yaml` — without it, intake imports stay in `extracting` / UI “reading”.

## Isolation model (attacker perspective)

1. **No public path.** No CloudFront/Envoy edge, no public DNS. The Ingress host
   (`piggies-preprod.lab.papita`) resolves only via LAN CoreDNS / Tailscale split-DNS.
   **The primary control is that the ingress VIP has no route from the internet** (no router
   port-forward). `ingress.allowedSourceRanges` is defence in depth only: behind MetalLB with
   `externalTrafficPolicy: Cluster` the client IP is SNAT-ed and the allowlist cannot discriminate.
2. **Default-deny NetworkPolicy** for every pod, then single-purpose allows:

   ```text
   ingress-nginx / tailscale ns ──▶ frontend ──▶ backend ──▶ postgres
                                                     │  └──▶ redis
                workers (outbox/projector/scans/receipt) ──▶ postgres, redis
   ```

   - Backend is reachable **only** from the frontend. Redis/Postgres only from backend/workers/migrate.
   - Egress to the internet is **off** (`networkPolicy.external.httpsEnabled=false`) — direct auth needs none.
     When Cognito is enabled, turn it on: only `backend` + `worker-outbox`, TCP 443, and private ranges
     (LAN, PVE, tailnet, link-local) are excluded so a compromised pod cannot pivot into misc-core/PVE.

3. **Pod hardening:** non-root uid 10001, `RuntimeDefault` seccomp, all capabilities dropped,
   no privilege escalation, no ServiceAccount token mounted. Postgres/Redis use read-only root FS.
4. **Separate state:** own DB, Redis and Secrets — a pre-prod compromise cannot read prod data.

NetworkPolicy needs a CNI that enforces it (Calico/Cilium). Verify before trusting it (see Verification).

## Who may make live changes

`kubectl exec` / `port-forward` go through the API server, so they work under default-deny and are
governed **only by RBAC** — that is the control point.

- Namespaced `Role` `…-operator`: pod exec/attach/port-forward, ephemeral debug containers,
  delete pods, patch/scale Deployments + StatefulSet, create/delete Jobs, read logs/events.
  Bound to Group `piggies-preprod-operators`. Secrets objects are **not** readable unless
  `access.rbac.allowSecrets=true` — but **exec into a pod exposes its env secrets**; treat operators
  as privileged.
- Namespaced `Role` `…-viewer`: read-only. Bound to Group `piggies-preprod-viewers`.
- No ClusterRole, nothing outside the namespace.

How a person becomes a member of those groups (outside the chart):

| Path          | Mechanism                                                                                                                                                                                                                                         |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Tailscale** | Tailscale Kubernetes operator API-server proxy in auth mode (`apiServerProxyConfig.mode: "true"`) + tailnet policy `grants` with `app: tailscale.com/cap/kubernetes` → `impersonate.groups: [piggies-preprod-operators]` for specific users/tags. |
| **PVE**       | Issue kubeconfig/client certs (or OIDC) whose `O=`/groups claim is `piggies-preprod-operators`; only for named PVE admins.                                                                                                                        |

Also restrict **network reach** in the tailnet ACL (only the same users/tags may reach the ingress
and the API-server proxy) so the two layers agree.

## Deploying (person or agent, local only)

Proxmox MCP is **not** required for Helm deploy — only kubectl/helm reachability. Use Proxmox (UI or optional
MCP) only if worker VMs are powered off (`./deploy/scripts/deploy-preprod.sh nodes`).

```bash
export PREPROD_KUBECONFIG="${PREPROD_KUBECONFIG:-$HOME/.kube/k8s-ha-admin.conf}"
S=./deploy/scripts/deploy-preprod.sh
$S nodes                      # Ready vs NotReady (no Proxmox call)
$S preflight                  # cluster reachable? namespace + permissions OK?
$S up --dry-run [--image-tag 1.10.0]
$S up --yes [--image-tag 1.10.0]   # released GHCR tag
# Local branch: build+push preprod-<sha> then helm (needs write:packages + read:packages):
#   GHCR_USER=… GHCR_TOKEN=… $S up --yes --from-local
$S verify --isolation         # allowed flows work; LAN / API server are blocked
$S status | logs backend | pause | resume | down [--purge]
```

First run only: export `GHCR_USER` and `GHCR_TOKEN` (`read:packages`; plain `gh auth token` often lacks this)
so the `ghcr-pull` Secret can be created. Postgres and JWT Secrets are generated randomly, never displayed,
never rotated by the script, and never stored in Git. `up` is atomic (`--atomic --wait`) and waits for the
alembic migrate hook. `down` keeps the data volume; `down --purge` deletes it.

## Prerequisites (cluster side)

1. **Reach the cluster:** be on the tailnet or PVE VPN with a kubeconfig that authenticates you.
2. **Permissions in `piggies-vetpharma-preprod`:** `admin` is needed to create the Roles/RoleBindings
   (otherwise use `up --no-rbac`). If the API server refuses with an _escalation_ error, you must also hold
   (or be allowed to `bind`) `pods/ephemeralcontainers`. NetworkPolicy works with `edit`. The namespace is
   created by the script if you may create namespaces, otherwise a cluster admin creates it.
   **ResourceQuota cannot be created by `admin`/`edit`** — a cluster admin adds one if you want a hard cap
   (suggested: 2 CPU / 3Gi requests, 20 pods, 20Gi storage).
3. **DNS:** CoreDNS record `piggies-preprod.lab.papita` → ingress VIP; tailnet split-DNS if used over Tailscale.
4. **Verify placeholders in `values.preprod.yaml`:** ingress-controller namespace (`ingress-nginx`),
   allowed CIDRs (`172.16.0.0/16`, `100.64.0.0/10`), and a block `StorageClass` (avoid NFS for Postgres).
5. **Auth decision:** pre-prod defaults to direct (password) auth. Direct Google/GitHub socials (no
   Cognito) need `GOOGLE_OAUTH_*` / `GITHUB_OAUTH_*` on Secret `piggies-vetpharma-app`, Secret
   `piggies-oauth-state` (`OAUTH_STATE_SECRET`), `frontend.oauthStateSecretName`, and
   `networkPolicy.external.httpsEnabled=true` (already set in `values.preprod.yaml`).
   **Google rejects `.lab.papita`** (not a public TLD). Pre-prod therefore fronts HTTPS on Tailscale
   MagicDNS via `deploy/preprod/tailscale-https-gw.yaml` (`piggies-preprod.<tailnet>.ts.net`,
   device tag `tag:piggies-preprod`). Tailnet ACL must grant `tag:auth-client → tag:piggies-preprod:443`
   (and `tagOwners` for that tag). Export `PREPROD_TS_AUTHKEY` once (auth key must allow
   `tag:piggies-preprod`) for Secret `tailscale/piggies-preprod-ts-auth`. Register OAuth on:
   - Origin: `https://piggies-preprod.tailf1ad0d.ts.net`
   - Callback: `https://piggies-preprod.tailf1ad0d.ts.net/api/auth/oauth/<google|github>/callback`
     (`frontend.publicOrigin` in `values.preprod.yaml`). LAN host `piggies-preprod.lab.papita` remains
     for password login only. Export OAuth env vars before `up`, or patch the app Secret.
     Cognito (optional): see the commented block in `values.preprod.yaml`; keep `PUBLIC_DIRECT_AUTH`
     unset/true to stay off Cognito.

## Verification

`deploy-preprod.sh verify --isolation` checks rollouts, `/health/ready`, and that the backend can reach
Postgres/Redis but **not** the misc-core LAN host or the Kubernetes API (a failure there means the CNI does
not enforce NetworkPolicy). Authorisation checks, run as a member of each group:

```bash
NS=piggies-vetpharma-preprod
helm -n $NS get hooks piggies-vetpharma-preprod | grep -E 'hook:|name:'   # migrate = post-install

# Authorisation
kubectl auth can-i create pods/exec -n $NS --as=u --as-group=piggies-preprod-operators      # yes
kubectl auth can-i create pods/exec -n $NS --as=u --as-group=piggies-preprod-viewers        # no
kubectl auth can-i get secrets      -n $NS --as=u --as-group=piggies-preprod-operators      # no
```

## Hot-change workflow

```bash
kubectl -n $NS exec -it sts/piggies-vetpharma-postgres -- psql -U piggies piggies
kubectl -n $NS exec -it deploy/piggies-vetpharma-redis -- redis-cli
kubectl -n $NS port-forward svc/piggies-vetpharma-postgres 5432:5432   # local psql / alembic
kubectl -n $NS set env deploy/piggies-vetpharma-backend LOG_LEVEL=DEBUG  # live env change
kubectl -n $NS rollout restart deploy/piggies-vetpharma-frontend
```

Live edits are overwritten by the next `helm upgrade` — commit anything you want to keep to values.
Take a `pg_dump` (a one-off Job or `exec`) before risky data changes; the PVC has no backup by default.

## Mirror production data into pre-prod

Treat the result as **prod-tier data** (PII / financial) even though the host is LAN/tailnet-only.

Production Postgres lives on misc-core (`postgres.hostHint`, typically `172.16.20.10`). Pre-prod
uses an in-cluster StatefulSet; pin the image to **PostgreSQL 18** (`values.preprod.yaml`) so a
prod dump can restore. With `persistence.enabled=false`, data is lost on pod reschedule.

```bash
export PREPROD_KUBECONFIG="${PREPROD_KUBECONFIG:-$HOME/.kube/k8s-ha-admin.conf}"
export KUBECONFIG="$PREPROD_KUBECONFIG"
NS=piggies-vetpharma-preprod
SNAP=$(mktemp -d /tmp/piggies-prod-snap-XXXXXX); chmod 700 "$SNAP"

# 1) Snapshot prod (PG18 client; never print DATABASE_URL / password)
#    Parse libpq env from the prod backend, then:
#    pg_dump --format=custom --no-owner --no-acl -f "$SNAP/piggies.dump"

# 2) Scale down DB writers in preprod
for d in backend worker-outbox worker-projector worker-receipt-extract worker-scans; do
  kubectl -n "$NS" scale deploy/piggies-vetpharma-$d --replicas=0
done

# 3) Restore into preprod Postgres (recreate empty DB owned by $POSTGRES_USER)
kubectl -n "$NS" cp "$SNAP/piggies.dump" piggies-vetpharma-postgres-0:/tmp/piggies.dump
kubectl -n "$NS" exec sts/piggies-vetpharma-postgres -- sh -ec '
  psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS \"$POSTGRES_DB\" WITH (FORCE);"
  psql -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE \"$POSTGRES_DB\" OWNER \"$POSTGRES_USER\";"
  pg_restore --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB" /tmp/piggies.dump || true
  rm -f /tmp/piggies.dump
'

# 4) Re-apply piggies_app grants (restore uses --no-acl; app does SET LOCAL ROLE piggies_app)
kubectl -n "$NS" exec sts/piggies-vetpharma-postgres -- sh -ec '
psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '"'"'piggies_app'"'"') THEN
    CREATE ROLE piggies_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE INHERIT NOLOGIN;
  END IF;
END \$\$;
GRANT USAGE ON SCHEMA public TO piggies_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO piggies_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO piggies_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO piggies_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO piggies_app;
GRANT piggies_app TO CURRENT_USER;
SQL
'

# 5) Migrate schema to match the running image (prod dump may lag HEAD)
kubectl -n "$NS" exec deploy/piggies-vetpharma-backend -- sh -ec 'cd /app && alembic upgrade head'
# Re-run step 4 after migrate so new tables get piggies_app grants.

# 6) Scale apps back; flush Redis (prod session cookies are useless here)
for d in backend frontend worker-outbox worker-projector worker-receipt-extract worker-scans; do
  kubectl -n "$NS" scale deploy/piggies-vetpharma-$d --replicas=1
done
kubectl -n "$NS" exec deploy/piggies-vetpharma-redis -- redis-cli FLUSHALL
S=.agents/skills/preprod-deploy/scripts/deploy-preprod.sh
$S verify
```

**Smoke after mirror**

1. Password or OAuth sign-in → tenant select → workbench loads (no `permission denied for table app_user`).
2. Insights overview / figures load (no missing `insights_fx_policy` / alembic lag).
3. `$S verify` green.

## Public edge rate limit (prod)

The public Envoy Gateway (`BackendTrafficPolicy/public-rate-limit` in `envoy-gateway-system`)
applies a **local** per-client budget. It was raised from **30 → 180 requests/minute** so a normal
SPA page load is not blocked; keep frontend fan-out bounded (`include_lines` on PO list, embedded
ration lines, `mapPool`, shared reference-data cache) rather than relying on the limit alone.

Canonical CRD snippet (not applied by this Helm chart): [`deploy/edge/public-rate-limit.yaml`](../deploy/edge/public-rate-limit.yaml).
Re-apply after Gateway rebuilds; confirm `targetRefs` still match the live Gateway name.

## Known limits

- Single-replica Postgres/Redis: no HA by design. Redis has no persistence (sessions drop on restart).
- Pre-prod Postgres currently uses `persistence.enabled=false` (`values.preprod.yaml`) because the
  NFS provisioner is unreachable from the cluster — data lives in **emptyDir** and is wiped on pod
  reschedule. Re-mirror from prod (or restore a dump) after restarts until a block StorageClass or
  working `nfs-csi` is available, then set `postgres.persistence.enabled=true`.
- Mirrored pre-prod data is **prod-tier** (PII / financial); keep the host LAN/tailnet-only.
- The app connects as the Postgres superuser created from the Secret (as in `compose.yaml`); the app
  sets `row_security = on`, but a dedicated non-superuser app role would be stronger.
- Resource sizes are starting points, not measured; `receipt-extract` is the likeliest to need more memory.
