# Multi-repo Helm deploy — strategy & architecture

**Audience:** Daniel (platform + app).
**Status:** **GitOps (Argo CD + ESO) live in prod** (`piggies-prod` manual sync on `main`, `values.prod.image.yaml`); push `papita-helm-deploy.yml` / `deploy-helm.sh` retired in Phase 3. `papita-helm.yml` (`use_fixture: true` lint/template) remains active on PRs. See **[MIGRATION-STATE.md](./MIGRATION-STATE.md)** and [`papita-terraform-proxmox-lab#127`](https://github.com/Elmorralito/papita-terraform-proxmox-lab/issues/127).
**Inputs:** Monica TF+Helm CI design (attached PDF); current state of this repo; hub integrator in `Elmorralito/papita-terraform-proxmox-lab`.

Shared Hatchet Lite control plane (topology, DNS, `hatchet` DB, scrape jobs): hub [`docs/ORCHESTRATOR.md`](https://github.com/Elmorralito/papita-terraform-proxmox-lab/blob/main/docs/ORCHESTRATOR.md). This repo’s chart only deploys **app workers** and registers tasks — see [orchestrator-tasks.md](orchestrator-tasks.md).

### Decisions locked

| Decision               | Choice                                                                      | Date       |
| ---------------------- | --------------------------------------------------------------------------- | ---------- |
| Deploy model (lab MVP) | **Push** — hub `helm upgrade` via reusable workflow + `repository_dispatch` | 2026-09-23 |
| GitOps (Argo/Flux)     | Deferred to Phase H4; keep charts/values Git-shaped for a clean cutover     | 2026-09-23 |
| Postgres               | **misc-core** LXC (`172.16.20.10`, VMID 230) — chart consumes Secret only   | 2026-09-23 |
| Ingress DNS            | **CoreDNS** `piggies.lab.papita` → ingress VIP `172.16.30.50`               | 2026-09-23 |
| Promote / deploy gate  | **GitHub Environment `papita-lab-helm`** — manual dispatch, no auto on `v*` | 2026-09-23 |
| Chart layout           | `deploy/helm/piggies-vetpharma`; one umbrella release                       | 2026-09-23 |

### Implemented paths

| Location                 | Path                                                                                     |
| ------------------------ | ---------------------------------------------------------------------------------------- |
| Hub schema / registry    | `connectors/helm.schema.json`, `connectors/helm.clients.registry.yaml`                   |
| Hub workflows            | `.github/workflows/reusable-helm.yml`, `dispatch-helm-deploy.yml`                        |
| Hub RBAC / CoreDNS docs  | `stacks/k8s-ha/addons/helm-deploy/`                                                      |
| Hub guide                | `docs/HELM-INTEGRATOR.md`                                                                |
| This repo chart          | `deploy/helm/piggies-vetpharma/`, `.papita/helm.yaml`                                    |
| This repo CI             | `.github/workflows/papita-helm.yml`, `papita-helm-deploy.yml`                            |
| This repo deploy scripts | `deploy/scripts/deploy-dev.sh` (Compose), `deploy/scripts/deploy-helm.sh` (hub dispatch) |

---

## 1. Current-state summary

| Layer                                 | Reality                                                                                                                                                                                        | PDF assumption                                 |
| ------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| This repo (`Piggies-VetPharma-Track`) | App monorepo: FastAPI + Next.js; CI for quality/tests; GHCR images on `v*` tags (`@.github/workflows/docker-release.yml`). **No Terraform, Helm, or kubeconfig.** Local stack is Compose only. | Mono-repo with `terraform/` + `helm/` together |
| Cluster                               | Live on Papita Proxmox lab: `stacks/k8s-ha` (kubeadm HA, MetalLB, ingress VIP `172.16.30.50`, NFS CSI). TF owns VMs; kubeadm/addons out of band.                                               | AWS EKS + OIDC kubeconfig                      |
| Multi-repo platform                   | Hub Hybrid D for guests **plus** Helm push connector (`docs/HELM-INTEGRATOR.md`). Client registered in `helm.clients.registry.yaml`.                                                           | N/A (PDF is mono-repo)                         |
| Secrets / runners                     | Hub holds MinIO + Proxmox + **`PAPITA_K8S_KUBECONFIG`**; live TF/Helm on `papita-lab`. Clients never get provider/kube secrets.                                                                | GitHub OIDC → IAM → EKS                        |

**Remaining before live upgrade:** hub merge + Environment/secret, apply RBAC + CoreDNS host, create app Secret to misc-core, client `PAPITA_HUB_DISPATCH_TOKEN`.

---

## 2. Recommendation

**Primary (MVP): Hybrid push — Option B adapted to Papita connectors**

- **Hub** (`papita-terraform-proxmox-lab`) owns: cluster TF (already), deploy RBAC, reusable Helm workflow, optional GitOps bootstrap later.
- **Consumers** (this repo and others) own: chart/values (or chart OCI), image digests, a thin `.papita/helm.yaml` (or extended `WorkloadRequest`), and a 10-line caller that never talks to the API server with long-lived creds.
- **Live `helm upgrade`** runs only on hub/`papita-lab` (same blast-radius rule as live Terraform).

**Do not use Option A** (`helm_release` in Terraform for app charts): mixes slow cluster state with fast app releases; a bad chart taints infra state; multi-team remote deploys become TF apply races.

**Graduate to Option C (GitOps)** once >1 app team or you need continuous drift heal: TF/hub bootstraps Argo CD or Flux once; consumers PR into a deploy path; CI stops pushing Helm.

```text
MVP path:  GHCR tag → papita-helm-deploy → hub Environment approval → helm upgrade
Later:     Consumer PR values → Argo/Flux reconcile → same cluster
```

---

## 3. Repo topology

```text
┌─────────────────────────────────────────────────────────────┐
│ papita-proxmox-lab                                          │
│   PVE nodes, Tailscale, bootstrap scripts                   │
└──────────────────────────▲──────────────────────────────────┘
                           │ VMs already applied
┌──────────────────────────┴──────────────────────────────────┐
│ papita-terraform-proxmox-lab  (HUB / platform)              │
│   envs/lab spoke_contract · stacks/k8s-ha                   │
│   connectors/ (iac + NEW helm)                              │
│   reusable-iac.yml · NEW reusable-helm.yml                  │
│   dispatch-apply · NEW dispatch-helm-deploy                 │
│   deploy registry: client → namespace, SA, allowed charts   │
│   optional later: Argo/Flux bootstrap                       │
└──────────────▲──────────────────────────▲───────────────────┘
               │ workflow_call / dispatch │ kube API (runner)
┌──────────────┴──────────┐    ┌─────────┴────────────────────┐
│ Piggies-VetPharma-Track │    │ other clients (save-ma-…)    │
│ · GHCR images           │    │ · same .papita/helm contract │
│ · deploy/helm/ (charts) │    └──────────────────────────────┘
│ · papita-helm.yml caller│
└─────────────────────────┘
```

| Owner              | Owns                                                                                                | Must not own                                   |
| ------------------ | --------------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| Hub                | Cluster TF, kube admin path on runner, Helm deploy workflow, namespace/RBAC policy, chart allowlist | App business logic, app image build            |
| This repo          | Dockerfiles, GHCR publish, Helm recipes + values overlays, caller workflows                         | Proxmox/MinIO tokens, cluster-admin kubeconfig |
| papita-proxmox-lab | Node/OS bootstrap                                                                                   | App Helm                                       |

---

## 4. Remote deploy contract

### 4.1 Manifest — `.papita/helm.yaml` (proposed)

Extend the hub schema (new `kind` or `spec.helm[]` on WorkloadRequest). Example for this repo:

```yaml
apiVersion: papita.izkolabs/v1
kind: HelmDeployRequest
metadata:
  client_id: piggies-vetpharma-track
  env: lab
spec:
  hub_ref: Elmorralito/papita-terraform-proxmox-lab@v1
  cluster: k8s-ha
  namespace: piggies-vetpharma # hub may create if registered
  release: piggies-vetpharma
  chart:
    path: deploy/helm/piggies-vetpharma # in consumer repo at sha
    # or: oci: ghcr.io/elmorralito/charts/piggies-vetpharma
  values_files:
    - deploy/helm/piggies-vetpharma/values.yaml
    - deploy/helm/piggies-vetpharma/values.lab.yaml
  set:
    backend.image.repository: ghcr.io/elmorralito/piggies-vetpharma-track-backend
    backend.image.tag: "{{ git_tag }}" # filled by caller
    frontend.image.repository: ghcr.io/elmorralito/piggies-vetpharma-track-frontend
    frontend.image.tag: "{{ git_tag }}"
  gates:
    require_image_digest: true
    smoke_path: /health # or chart helm test
```

### 4.2 Hub registry — `connectors/helm.clients.registry.yaml` (proposed)

```yaml
piggies-vetpharma-track:
  repository: Elmorralito/Piggies-VetPharma-Track
  cluster: k8s-ha
  namespaces: [piggies-vetpharma]
  service_account: github-deploy-piggies # Role: edit in ns only
  allowed_chart_paths: ["deploy/helm/**"]
  environments: [lab] # prod later + GitHub Environment gate
  auto_deploy_on_tag: true # optional
```

### 4.3 AuthN / AuthZ

| Principle                         | Mechanism                                                                                                                                                           |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| No static kubeconfig in app repos | Hub runner uses kubeconfig (or short-lived token) stored as hub secret / generated from cluster admin bootstrap; scoped via per-client ServiceAccount + RoleBinding |
| Cross-repo trigger                | Client `PAPITA_HUB_DISPATCH_TOKEN` (already in IaC path) → `repository_dispatch` with `client_id`, `sha`, `image_tag`, `command=helm-deploy`                        |
| Promotion                         | GitHub Environment `papita-lab-helm` (and later `prod`) with required reviewers                                                                                     |
| Image trust                       | Prefer digest (`@sha256:…`) from GHCR after `docker-release`; hub rejects mutable `latest` for non-lab if policy says so                                            |

Homelab note: AWS OIDC→EKS from the PDF does **not** apply. Keep the existing self-hosted runner model; optionally add a deploy-only kubeconfig secret on the hub, never on consumers.

### 4.4 Workflow API (`workflow_call` + dispatch)

**Inputs:** `client_id`, `env`, `ref`/`sha`, `command` (`lint` | `template` | `diff` | `upgrade`), `image_tag` or digests.

**Sequence (live upgrade):**

1. Resolve registry → clone consumer at `sha`.
2. Validate manifest + chart path allowlist + namespace.
3. `helm lint` / `helm template` | conftest (optional).
4. `helm upgrade --install` with values + digests (`--wait --timeout 40m` on hub; migrate hook + cold pulls).
5. `deploy/scripts/post-helm-smoke.sh` (consumer) — in-cluster health, OpenAPI gates, optional ingress/public edge.
6. `kubectl rollout status` / `helm test`; on failure `helm rollback` + fail.

**Concurrency:** one deploy lock per `(cluster, namespace, release)` (GHA concurrency group).

**Race with cluster TF:** Helm jobs must not run while `stacks/k8s-ha` apply is in progress (hub concurrency group shared or “cluster-ready” check). App Helm never blocks or is blocked by guest qemu applies for other clients except shared runner capacity.

### 4.5 How this repo plugs in

After `@.github/workflows/docker-release.yml` succeeds on tag `v*`, it dispatches `papita-helm-deploy.yml` at that tag. A manual dispatch can still pin another ref. The hub upgrade still waits on Environment `papita-lab-helm` when that environment requires reviewers.

```text
docker-release (GHCR)
        │
        ▼  workflow_dispatch at the tag
papita-helm-deploy → hub dispatch-helm-deploy
        │                Environment: papita-lab-helm (required reviewers)
        │                · clone this repo @ tag
        │                · helm upgrade piggies-vetpharma
        ▼
rollout + smoke → notify
```

Postgres is **out of the Helm chart**: provisioned via Papita IaC (`misc-core` LXC/OCI or equivalent client stack); chart values only receive `DATABASE_URL` (secret) pointing at that guest.

Ingress: chart Ingress → MetalLB/nginx VIP `.50`; hub or addons maintain **CoreDNS** hosts for the chosen hostname(s).

PR path: `helm lint` / `helm template` via hub reusable workflow with **fixture/no-cluster** or read-only `helm diff` if a deploy SA is available — mirror IaC “fixture on client, live on hub.”

---

## 5. CI/CD sequence (lifecycles)

```text
Cluster lifecycle (slow)          App lifecycle (fast)
───────────────────────          ────────────────────
PR → tf plan (Atlantis/GHA)      PR → app tests + helm lint/template
merge → tf apply k8s-ha          merge/tag → build → GHCR
addons (MetalLB, CSI) once       dispatch → helm upgrade (hub)
                                 smoke / rollback
nightly: tf drift + helm diff    nightly: helm diff per registered release
```

Steal from the PDF: pre-commit helmlint later; PR comments for template/diff; approval Environments; auto-rollback on failed rollout. Drop: embedding Helm in the same mono-repo TF apply job; AWS Infracost unless you add cloud cost later.

---

## 6. Phased roadmap

| Phase         | Scope                                                                                                                                                | Exit check                                           |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------- |
| **H0**        | Docs + schema draft; register helm client alongside existing IaC registry entry                                                                      | Contract reviewed                                    |
| **H1 MVP**    | Hub `reusable-helm.yml` + `dispatch-helm-deploy`; deploy SA + namespace on `k8s-ha`; this repo: chart stub + caller + post-`docker-release` dispatch | Tag `v*` deploys backend(+frontend) to lab namespace |
| **H2**        | Policy: allowlist, digest-only, Environment gate; `helm diff` on PR via hub                                                                          | PR shows diff comment                                |
| **H3**        | Second consumer on same contract                                                                                                                     | Two clients, zero shared kubeconfig in apps          |
| **H4 GitOps** | Bootstrap Argo/Flux from hub; consumers PR values only; retire push upgrade for prod                                                                 | Drift self-heals; CI becomes “merge to deploy repo”  |

**Out of scope for v1 (align with `@docs/strategy.md`):** multi-cluster, Kafka, Redis, prod promotion machinery, putting app charts into Terraform state, rewriting hexagonal backend for k8s.

---

## 7. Open questions

All lab-MVP product questions settled (see **Decisions locked**). Remaining are implementation details only (exact hostname string, CoreDNS ConfigMap ownership in hub vs chart hook, which Environment name on GitHub).

---

## 8. Next implementation slice (tickets)

**Done (scaffold):** hub schema/registry/workflows, RBAC manifests, this repo chart + callers.

**Ops / remaining before first live upgrade:**

1. Hub: create Environment `papita-lab-helm` + secret `PAPITA_K8S_KUBECONFIG`; merge workflows to hub `main`.
2. Cluster: `kubectl apply -f stacks/k8s-ha/addons/helm-deploy/rbac-piggies.yaml`; CoreDNS host `piggies.lab.papita` → `.50`.
3. Cluster: Secret `piggies-vetpharma-app` with `DATABASE_URL` → misc-core `172.16.20.10`.
4. This repo: secret `PAPITA_HUB_DISPATCH_TOKEN`; merge chart/workflows; publish a `v*` image. `docker-release.yml` dispatches `papita-helm-deploy` at that tag. A manual run can still pin another ref.
5. Optional: GHCR `imagePullSecret` if packages are private.
   )
