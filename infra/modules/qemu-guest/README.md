# qemu-guest (hub mirror)

Mirrored from [`papita-terraform-proxmox-lab/modules/qemu-guest`](https://github.com/Elmorralito/papita-terraform-proxmox-lab/tree/main/modules/qemu-guest) so fixture CI can plan without cloning the private hub.

When the hub module changes, re-copy `main.tf` + `versions.tf` from that path and re-run `terraform init -upgrade` under `infra/`.
