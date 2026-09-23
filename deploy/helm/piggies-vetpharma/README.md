# piggies-vetpharma Helm chart

Umbrella release for backend + frontend on Papita `k8s-ha`.

- Manifest: [`.papita/helm.yaml`](../../../.papita/helm.yaml)
- Platform: hub push integrator (`docs/HELM-INTEGRATOR.md` in papita-terraform-proxmox-lab)
- DB: **misc-core** LXC `172.16.20.10` — create Secret `piggies-vetpharma-app` before upgrade

```bash
helm lint deploy/helm/piggies-vetpharma
helm template piggies-vetpharma deploy/helm/piggies-vetpharma -f deploy/helm/piggies-vetpharma/values.lab.yaml
```
