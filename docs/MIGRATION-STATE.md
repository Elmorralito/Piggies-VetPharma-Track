# Piggies VetPharma — Migration State

> **Superseded (2026-12-21).** Epic [`papita-terraform-proxmox-lab#127`](https://github.com/Elmorralito/papita-terraform-proxmox-lab/issues/127) is no longer the active direction. Argo CD Phases 1–3 are replaced by Compose-on-PVE. Keep only Phase 3 hygiene (revoke the push service account and kubeconfig). No new Argo CD or ESO work. **Argo CD, CT-SYNC, and ESO stay only until P5 decommission** — do not expand the Argo registry or add new Applications. Active plan: [migration/compose-pve-migration.md](./migration/compose-pve-migration.md). Hub strategy decision D2: [`compose-pve-hub-migration-strategy.md`](https://github.com/Elmorralito/papita-terraform-proxmox-lab/blob/main/docs/research/compose-pve-hub-migration-strategy.md). Owner accepted Piggies prod disruption for the K8s decommission.

**Current Compose-on-PVE state (2026-12-28):** **Piggies prod (`v2.4.2`) is live and healthy on `CT 264` (`piggies-prod`)**, serving `https://piggies.agroinversionesrbsas.com/login` (HTTP 200). `save-ma-money` prod deployment is omitted/deferred from P2 (stays idle, LAN/Tailscale-only). Preprod has been decommissioned (P5).

**Archival snapshot:** `2026-12-06 ~22:50 UTC` (`17:50 ET`) — Argo CD / `k8s-ha` tracker below is historical.
**Tracking epic:** [`papita-terraform-proxmox-lab#127`](https://github.com/Elmorralito/papita-terraform-proxmox-lab/issues/127) — **superseded**
**Hub migration state:** [`papita-terraform-proxmox-lab/docs/MIGRATION-STATE.md`](https://github.com/Elmorralito/papita-terraform-proxmox-lab/blob/main/docs/MIGRATION-STATE.md)
**Deploy docs:** [multi-repo-helm-deploy.md](./multi-repo-helm-deploy.md) (preprod decommissioned)

---

## 1. Current Migration Status

| Phase       | Scope for This Repo                                                                                                                    | Status                        | Notes                                                                                                                                                                                                   |
| ----------- | -------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Phase 0** | Cluster topology recovery (`k8s-ha` on Proxmox)                                                                                        | **Complete**                  | `1×CP (4c/4G)` + `2×20G` workers live & Ready; `nfs-csi` rev 2 deployed; retired VMs destroyed                                                                                                          |
| **Phase 1** | Prepare chart (`migrate-job.yaml`, `smoke-job.yaml`, `external-secrets.yaml`, `values.preprod.image.yaml`) + preprod Argo CD auto-sync | **Complete (preprod paused)** | Chart prep merged (#244); Argo CD `v3.6.4`, ESO `0.14.4` (`aws-ssm-lab` Valid), and `/papita/lab/*` SSM params live; preprod intentionally paused until DB recovery                                     |
| **Phase 2** | Add `values.prod.image.yaml`, adopt `piggies-prod` Argo CD `Application` (manual sync on `main`)                                       | **Complete**                  | `piggies-prod` `Synced / Healthy` via Argo CD at `1.43.0`; `public-edge-smoke.yml` passing                                                                                                              |
| **Phase 3** | Replace `papita-helm-deploy.yml` / `deploy-helm.sh` dispatch with image-PR bumps; retire `github-deploy-piggies`                       | **In progress**               | Image publish (`docker-release.yml`) dispatches `argo-prod-deploy.yml` (pin + Argo sync); Semantic Release skips `chore(gitops):` bumps; `papita-helm-deploy.yml` retired (`papita-helm.yml` lint kept) |

---

## 2. Production (`piggies-vetpharma`) Live State

- **Release:** `piggies-vetpharma` rev `88` (`piggies-vetpharma-0.2.2`, image tag `1.41.0`), still deployed via push CI.
- **Health:** **Healthy.** `backend` `2/2`, `frontend` `1/1`, `redis` `1/1`, `worker-heavy` `1/1`, `worker-realtime` `1/1`. Public edge `https://app.example.com` and `orchestrator/hatchet-lite` (`1/1`) are healthy; Postgres is on `misc-core` `CT 230` (`192.0.2.10`).
- **Live `kubectl` drift vs. Helm chart defaults (must be reconciled before Phase 2 Argo CD adoption):**
  - `deploy/piggies-vetpharma-backend` scaled manually to `2` replicas (`values.yaml` still specifies `1`).
  - `deploy/piggies-vetpharma-frontend` manually patched to drop `nodeSelector` (`kubernetes.io/hostname: k8s-worker-03`, since `k8s-worker-03` was retired).
  - `ingress-nginx/ingress-nginx-controller` scaled to `2` replicas with `topologySpreadConstraints` on `kubernetes.io/hostname` (hub addon drift).
- **Phase 0 rolling-worker pod placement (`2026-12-06`):** `k8s-worker-01` (`1195m CPU / 1714 MiB RAM` req) holds all prod singletons (`frontend`, `redis`, `k8s-public-gw`, `envoy-public`, `hatchet-lite`) plus 1 of 2 `backend` pods; `k8s-worker-02` (`860m CPU / 1850 MiB RAM` req) holds `worker-heavy`, `worker-realtime`, `nfs-csi`, and the 2nd `backend` pod. Combined requests fit on one `8 GiB` worker (`3564 / 8029 MiB` allocatable), and draining/resizing `k8s-worker-02` onto `pve-004` (`20 GiB`) first avoids draining prod singletons twice or onto an `8 GiB` node (after stopping retired `243`/`247`/`248`/`249` to free host RAM).

---

## 3. Pre-prod (`piggies-vetpharma-preprod`) — Decommissioned

- **Status:** **Decommissioned (`#315`).** Preprod deploy scripts (`deploy/scripts/deploy-preprod.sh`, `deploy/scripts/sync-barely-ai-preprod.sh`), `.agents/skills/preprod-deploy/`, and `docs/preprod-environment.md` have been removed. Do not re-enable `piggies-preprod` or add preprod Compose overlays.
- **Archival note (`2026-12-06`):** `piggies-vetpharma-preprod` rev `95` (`piggies-vetpharma-0.2.2`, image tag `preprod-c11de3462abe`, `postgres.enabled=true`, `persistence.enabled=false`) was left down after Phase 0 `emptyDir` wipe and partial dump restore (`alembic_version = 0107_receipt_ai_feedback_detach_import`), and was retired with the K8s cluster decommission.

---

## 4. Chart & CI Readiness Gaps (for Phases 1–3)

1. **`deploy/helm/piggies-vetpharma/templates/migrate-job.yaml`:** Still uses `{{ .Release.Revision }}` in the Job name and `ttlSecondsAfterFinished: 600` (needs Argo CD `PreSync` hook hygiene).
2. **Missing Argo CD / ESO chart assets:**
   - `deploy/helm/piggies-vetpharma/templates/smoke-job.yaml` (`PostSync` hook)
   - `deploy/helm/piggies-vetpharma/templates/external-secrets.yaml` (ESO mappings for `/papita/lab/*`)
   - `deploy/helm/piggies-vetpharma/values.preprod.image.yaml` and `values.prod.image.yaml`
   - `modules/backend/tests/architecture/test_helm_values_invariants.py` coverage for new image overlays
3. **CI workflows:** `.github/workflows/public-edge-smoke.yml` does not exist yet; `.github/workflows/papita-helm-deploy.yml` and `deploy/scripts/deploy-helm.sh` remain active until Phase 3.
