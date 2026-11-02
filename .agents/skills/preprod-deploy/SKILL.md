---
name: preprod-deploy
description: Deploys, verifies, pauses, resumes, or tears down the private pre-prod instance (Helm release piggies-vetpharma-preprod in the k8s-ha cluster, reachable only via PVE LAN and Tailscale) by running deploy/scripts/deploy-preprod.sh locally. Use when the user asks to deploy, activate, update, check, pause, resume, or remove pre-prod, UAT, or the near-prod test environment. Never for prod/lab and never from CI.
disable-model-invocation: true
---

# Pre-prod deploy (local only)

Pre-prod is for rapid development and near-prod (UAT) testing. It is deployed **by a person or agent from
a machine that can reach the cluster**, using that machine's own kubeconfig. All logic is in
`deploy/scripts/deploy-preprod.sh`; do not re-implement it with raw `helm`/`kubectl`.

## Hard rules

1. **Never via CI.** Do not add or trigger a workflow, `repository_dispatch`, hub manifest, or
   `.papita/*` file for pre-prod. If asked to automate it in CI, decline and explain it is intentionally local.
   The script already aborts when `CI`, `GITHUB_ACTIONS`, etc. are set; never unset them to get around that.
2. **Never touch prod/lab.** Use only the script. Do not pass `values.public.yaml` / `values.lab.yaml`, and do not
   run `helm`/`kubectl` against namespace `piggies-vetpharma` or release `piggies-vetpharma`.
3. **Never expose secrets.** Do not `kubectl get secret -o yaml`, echo tokens, or put tokens in command
   arguments. The script generates Postgres/JWT secrets itself and never prints them.
4. **`--yes` only on explicit request.** Pass `--yes` (non-interactive consent) only when the user asked in
   this conversation to deploy/change pre-prod, and only after showing them the target (context + server).
5. **Destructive actions need a fresh confirmation each time:** `down --purge` (deletes the database
   volume and Secrets). Use AskQuestion; `down` without `--purge` keeps data.

## Workflow

Copy and track:

```
- [ ] 1. preflight       (cluster reachable, permissions, target shown)
- [ ] 2. up --dry-run    (offline lint + resource list)
- [ ] 3. confirm target with the user (context, server, namespace, image tag)
- [ ] 4. up --yes        (atomic; runs alembic migrate hook; verifies)
- [ ] 5. verify --isolation
- [ ] 6. report (see below)
```

```bash
S=./deploy/scripts/deploy-preprod.sh
$S preflight
$S up --dry-run [--image-tag 1.9.0]       # default tag = Chart.yaml appVersion; leading "v" is stripped
$S up --yes [--image-tag 1.9.0] [--no-rbac]
$S verify --isolation
```

Other commands: `status`, `logs <component> [--follow]` (backend, frontend, redis, postgres, migrate,
worker-outbox, worker-projector, worker-scans, worker-receipt-extract), `pause` / `resume` (stop pods, keep
data), `down [--purge] --yes`. Select a cluster context with `PREPROD_KUBE_CONTEXT=<name>`; otherwise the
current kubectl context is used.

### Cursor sandbox

Reaching the cluster (tailnet/PVE VPN) and `~/.kube` needs network access outside the default sandbox: run the
script with `required_permissions: ["full_network"]` (or `all` if the kubeconfig or VPN is still blocked).

### First run

The `ghcr-pull` Secret is created once from `GHCR_USER` + `GHCR_TOKEN` (needs `read:packages`). Do not ask the
user to paste a token into chat. Either they export them, or run inline:
`GHCR_USER=<user> GHCR_TOKEN="$(gh auth token)" $S up --yes`. If the pull fails with 401, the `gh` token lacks
`read:packages`; ask the user to export a suitable PAT themselves.

## Failure guide

| Message / symptom                                      | Meaning and action                                                                                                                       |
| ------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `CI environment detected`                              | Correct behaviour. Run from a local shell, not CI.                                                                                       |
| `cannot reach the cluster`                             | Not on tailnet/PVE VPN, or wrong context. Ask the user to connect; check `kubectl config current-context`.                               |
| `you cannot create Roles here`                         | Identity lacks namespace `admin`. Re-run with `--no-rbac` (live-access Roles are then skipped) or ask an admin.                          |
| `namespace ... is missing and you cannot create it`    | Cluster admin must create `piggies-vetpharma-preprod`.                                                                                   |
| `PVC ... exists but Secret ... is missing`             | A data volume survived without its DB password. Restore the Secret, or (with fresh user confirmation) `down --purge --yes` and redeploy. |
| `secret ghcr-pull is missing`                          | See First run.                                                                                                                           |
| helm `--atomic` rollback / migrate hook failed         | `logs migrate`, `logs backend`, `status`. Release is rolled back; data volume is kept.                                                   |
| `verify --isolation` FAIL on a "must be blocked" probe | NetworkPolicy is not enforced by the CNI. Report it; do not call pre-prod isolated.                                                      |
| `ImagePullBackOff` / 404 on tag                        | That tag was never published (see Limits).                                                                                               |

## Reporting back

State: context and server, namespace, image tag, `verify` result (pass/fail per check), and the access
path (ingress host `piggies-preprod.lab.papita` over LAN/tailnet, or `kubectl port-forward`). Never include
secret values. Mention anything that failed or was skipped (e.g. `--no-rbac`).

## Limits

- Images are published only for released `v*` tags (`docker-release.yml`), so `--image-tag` must be a
  released version; unreleased branches cannot be deployed yet.
- Single replicas; Redis is ephemeral; the Postgres volume has no backup. Take a `pg_dump` before risky data changes.
- Not covered by this skill: Cognito wiring for pre-prod, ingress DNS, cluster-side prerequisites. See
  `docs/preprod-environment.md`.
