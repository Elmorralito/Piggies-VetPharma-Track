# piggies-vetpharma Helm chart

Umbrella release for backend + frontend on Papita `k8s-ha`.

- Manifest: [`.papita/helm.yaml`](../../../.papita/helm.yaml)
- Platform: hub push integrator (`docs/HELM-INTEGRATOR.md` in papita-terraform-proxmox-lab)
- DB: **misc-core** LXC `172.16.20.10` — create Secret `piggies-vetpharma-app` before upgrade

## Image tags (required)

`docker-release.yml` publishes **semver without a leading `v`**:

| Git tag  | GHCR tags                                               |
| -------- | ------------------------------------------------------- |
| `v0.1.0` | `0.1.0`, `0.1`, `latest`, and (after fix) also `v0.1.0` |

Use **`image_tag=0.1.0`** in `papita-helm-deploy` (a leading `v` is stripped automatically).

## Private GHCR pull

Packages are private (401 without auth). Create a pull Secret before upgrade:

```bash
# PAT needs read:packages (classic) or Packages read on these images.
kubectl -n piggies-vetpharma create secret docker-registry ghcr-pull \
  --docker-server=ghcr.io \
  --docker-username=YOUR_GITHUB_USER \
  --docker-password=YOUR_PAT_WITH_READ_PACKAGES
```

`values.lab.yaml` references `imagePullSecrets: [{name: ghcr-pull}]`.

```bash
helm lint deploy/helm/piggies-vetpharma
helm template piggies-vetpharma deploy/helm/piggies-vetpharma -f deploy/helm/piggies-vetpharma/values.lab.yaml
```
