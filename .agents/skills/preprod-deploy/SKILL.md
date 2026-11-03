---
name: preprod-deploy
description: >-
  Deploys, verifies, pauses, resumes, or tears down private pre-prod
  (namespace/release piggies-vetpharma-preprod on k8s-ha) via the bundled script
  .agents/skills/preprod-deploy/scripts/deploy-preprod.sh (wraps deploy/scripts/deploy-preprod.sh).
  Supports released --image-tag and local HEAD via build-push / up --from-local.
  Use when the user asks to deploy, activate, update, check, pause, resume, or remove
  pre-prod, UAT, or the near-prod test environment. Never for prod/lab and never from CI.
  Proxmox MCP is optional (node power only), not required for Helm deploy.
disable-model-invocation: true
---

# Pre-prod deploy (local only)

## Script integration (mandatory)

All cluster mutations go through the **skill entrypoint**. Do not re-implement with raw `helm`/`kubectl`.

```bash
# From repo root — this is the only invoke path agents should use:
S=.agents/skills/preprod-deploy/scripts/deploy-preprod.sh
# Implementation (same CLI): deploy/scripts/deploy-preprod.sh
```

| Piece           | Path                                                      |
| --------------- | --------------------------------------------------------- |
| This skill      | `.agents/skills/preprod-deploy/SKILL.md`                  |
| Entrypoint      | `.agents/skills/preprod-deploy/scripts/deploy-preprod.sh` |
| Implementation  | `deploy/scripts/deploy-preprod.sh`                        |
| Chart / overlay | `deploy/helm/piggies-vetpharma` + `values.preprod.yaml`   |
| Human docs      | `docs/preprod-environment.md`                             |

Commands (see `$S help`): `preflight` · `nodes` · `build-push` · `up` · `status` · `verify` · `logs` · `pause` · `resume` · `down`.

## Verdict: Proxmox MCP is optional

Helm/kubectl against `k8s-ha` is the critical path. Proxmox (UI, `qm start`, or optional `proxmox-ve` MCP) is only for **powering guests** when nodes are down. If the API answers and nodes are Ready, skip Proxmox.

## Hard rules

1. **Never via CI** — script refuses `CI` / `GITHUB_ACTIONS` / etc.; never unset them to bypass.
2. **Never touch prod/lab** — no `values.public.yaml` / `values.lab.yaml`; never ns `piggies-vetpharma` or release `piggies-vetpharma`.
3. **Never expose secrets** — no `kubectl get secret -o yaml`, no GHCR/PVE tokens in chat or argv.
4. **`--yes` only on explicit user request** this turn, after printing context + server.
5. **`down --purge`** needs a fresh confirmation each time (AskQuestion).
6. **Do not hard-require Proxmox MCP** — if missing/red, use `$S nodes` + manual power instructions.

## Auth / env

```bash
export PREPROD_KUBECONFIG="${PREPROD_KUBECONFIG:-$HOME/.kube/k8s-ha-admin.conf}"
# optional: PREPROD_KUBE_CONTEXT=…
# GHCR_USER + GHCR_TOKEN: read:packages (pull secret); write:packages for build-push/--from-local
# GHCR_OWNER default elmorralito
```

Prefer admin kubeconfig over restricted SAs (e.g. `piggies-deploy`). Plain `gh auth token` often lacks `read:packages`.

## Workflow

```
- [ ] 1. export PREPROD_KUBECONFIG (+ GHCR_* if pull/push needed)
- [ ] 2. $S nodes && $S preflight
- [ ] 3. image: --image-tag <semver>  OR  --from-local / build-push
- [ ] 4. $S up --dry-run …
- [ ] 5. show target; get user go-ahead
- [ ] 6. $S up --yes …
- [ ] 7. $S verify [--isolation]
- [ ] 8. report (below)
```

```bash
S=.agents/skills/preprod-deploy/scripts/deploy-preprod.sh
export PREPROD_KUBECONFIG="${PREPROD_KUBECONFIG:-$HOME/.kube/k8s-ha-admin.conf}"

$S nodes
$S preflight

# A) Released GHCR tag:
$S up --dry-run --image-tag 1.10.0
$S up --yes --image-tag 1.10.0

# B) Current HEAD → build, push preprod-<sha>, helm with pullPolicy=Always:
#    GHCR_USER=… GHCR_TOKEN=…   # write:packages + read:packages
$S up --yes --from-local
# or: $S build-push && $S up --yes --image-tag preprod-<sha> --pull-policy Always

$S verify --isolation
$S status | $S logs backend
```

Other: `pause` / `resume` · `down [--purge] --yes` · `logs <component> [--follow]`
(components: backend frontend redis postgres migrate worker-outbox worker-projector worker-scans worker-receipt-extract).

### Cursor sandbox

Use Shell `required_permissions: ["full_network"]` or `["all"]` so kubeconfig / tailnet work.

### First-run ghcr-pull

Created once from `GHCR_*`. Do not ask the user to paste tokens into chat. If 401/403, packages scope is missing. Cluster-admin may copy `ghcr-pull` from another ns with kubectl **without** printing `.data`.

## Proxmox MCP unavailable

1. `$S nodes` — API down → user joins tailnet/VPN; stop (MCP cannot fix that).
2. API up, nodes NotReady → user starts VMs in Proxmox UI / `qm start`, then uncordon if needed.
3. Use `pve_start_guest` **only** if user attached proxmox skill / MCP is green **and** asked to power lab.
4. Then `$S preflight` → `$S up`.

## Failure guide

| Symptom                          | Action                                                                               |
| -------------------------------- | ------------------------------------------------------------------------------------ |
| `CI environment detected`        | Run locally, not CI.                                                                 |
| `cannot reach the cluster`       | Tailnet/VPN + `PREPROD_KUBECONFIG`.                                                  |
| `you cannot create Roles here`   | `--no-rbac` or ask admin.                                                            |
| ns missing / cannot create       | Cluster admin creates `piggies-vetpharma-preprod`.                                   |
| PVC exists, DB Secret missing    | Restore Secret or confirmed `down --purge --yes`.                                    |
| `ghcr-pull` missing              | Export packages-capable `GHCR_*`.                                                    |
| atomic rollback / migrate fail   | `$S logs migrate` / `backend` / `status`; check controller-manager / EndpointSlices. |
| isolation "must be blocked" open | CNI not enforcing NetworkPolicy — report; do not call isolated.                      |
| ImagePullBackOff / 401 / 403     | Fix pull secret or `build-push` / `--from-local`.                                    |
| Nodes NotReady; no MCP           | Proxmox UI / `qm start`.                                                             |
| PVC Pending / NFS                | Lab storage; preprod may use emptyDir (`persistence.enabled=false`) — ephemeral.     |

## Report back

Context + server, namespace, image tag (`--from-local`?), verify pass/fail, access (`piggies-preprod.lab.papita` or port-forward). No secrets. Note skips (`--no-rbac`, Proxmox unused, isolation fail).

## Limits

- Released: `--image-tag` = published semver (`docker-release.yml`).
- Dev: `build-push` / `--from-local` → `preprod-<gitsha>` on same GHCR repos (Docker + write:packages).
- Single replicas; Redis ephemeral; Postgres may be emptyDir — no backup.
- Out of scope: Cognito, DNS, full CNI/NFS repair → `docs/preprod-environment.md`.
