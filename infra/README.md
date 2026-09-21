# Lab infra (Papita spoke)

Thin Terraform root for Proxmox cluster `pvecm-oldtimers` via hub [`papita-terraform-proxmox-lab`](https://github.com/Elmorralito/papita-terraform-proxmox-lab).

| Path                          | Role                                               |
| ----------------------------- | -------------------------------------------------- |
| `../.papita/iac.yaml`         | WorkloadRequest manifest                           |
| `spoke_contract.fixture.json` | Offline hub contract for CI                        |
| `modules/qemu-guest`          | Hub module mirror (`manage=false` stub by default) |

## Fixture plan (no MinIO / Proxmox)

```bash
cd infra
terraform init -backend=false
terraform plan -var='use_fixture=true'
```

## Live hub contract

Needs Tailscale + MinIO creds + self-hosted `papita-lab` runner (hub `docs/RUNNER.md`):

```bash
export AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=…
terraform init -backend=false
terraform plan -var='use_fixture=false' -var='use_remote_state=true'
```

Guest create: `-var='manage=true' -var='clone_vmid=<template>'` plus a real Proxmox API token. Do not recreate infra VMIDs 100/101.

After the guest exists, run containers with [`../deploy/lab/README.md`](../deploy/lab/README.md).
