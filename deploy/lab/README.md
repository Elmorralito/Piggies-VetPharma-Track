# Lab runtime on Proxmox

Runtime model: **one qemu guest** (`vp-lab`, VMID **230**) declared in [`.papita/iac.yaml`](../../.papita/iac.yaml) / [`infra/`](../../infra/), with **Docker Compose** pulling GHCR images from [`.github/workflows/docker-release.yml`](../../.github/workflows/docker-release.yml).

Hub does not yet expose `lxc_guest`; containers run **on the guest**, not as Proxmox LXC.

## Prerequisites

1. Spoke fixture plan green: see [`infra/README.md`](../../infra/README.md).
2. Live guest: `manage=true` + `clone_vmid` + Proxmox token on self-hosted `papita-lab` runner (hub apply policy — no apply on PR).
3. Guest has Docker Engine + Compose plugin; can reach `ghcr.io` (and Tailscale/LAN as needed).
4. Published images for the tag you want (`v*` tag or `latest`).

## Deploy on the guest

```bash
# On vp-lab (or from a jump host with docker context):
git clone git@github.com:Elmorralito/Piggies-VetPharma-Track.git
cd Piggies-VetPharma-Track/deploy/lab
cp .env.example .env   # set POSTGRES_PASSWORD, JWT_SECRET_KEY, IMAGE_TAG

# Private packages:
echo "$GHCR_TOKEN" | docker login ghcr.io -u Elmorralito --password-stdin

export IMAGE_TAG=1.2.3   # or leave latest
export BACKEND_IMAGE=ghcr.io/elmorralito/piggies-vetpharma-track-backend:${IMAGE_TAG}
export FRONTEND_IMAGE=ghcr.io/elmorralito/piggies-vetpharma-track-frontend:${IMAGE_TAG}

docker compose pull
docker compose up -d
docker compose ps
```

Health: API `:8000/health/live`, UI `:3000`.

## Promote a release

1. Publish via `docker-release` on a `v*` tag.
2. Set `IMAGE_TAG` / image vars on the guest to that version.
3. `docker compose pull && docker compose up -d`.

Terraform `image_tag` output (`infra` → `ghcr_images`) documents the intended tag; Compose env is the runtime SSOT until cloud-init injection is added.

## Boundaries

| Owns                                      | Repo                           |
| ----------------------------------------- | ------------------------------ |
| Cluster facts, qemu module, MinIO state   | `papita-terraform-proxmox-lab` |
| Node/HA bootstrap                         | `papita-proxmox-lab`           |
| App images + this Compose + spoke request | this repo                      |
