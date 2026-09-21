data "terraform_remote_state" "papita_lab" {
  count = var.use_fixture ? 0 : (var.use_remote_state ? 1 : 0)

  backend = "s3"
  config = {
    bucket                      = var.hub_state_bucket
    key                         = var.hub_state_key
    region                      = "us-east-1"
    endpoints                   = { s3 = var.minio_endpoint }
    skip_credentials_validation = true
    skip_requesting_account_id  = true
    skip_metadata_api_check     = true
    skip_region_validation      = true
    use_path_style              = true
  }
}

locals {
  fixture = jsondecode(file("${path.module}/spoke_contract.fixture.json"))
  # jsonencode/decode keeps fixture vs remote object types aligned for Terraform.
  lab = jsondecode(
    var.use_fixture || !var.use_remote_state
    ? jsonencode(local.fixture)
    : jsonencode(data.terraform_remote_state.papita_lab[0].outputs.spoke_contract)
  )

  storage_map = {
    main      = local.lab.storage_ids.main
    media     = local.lab.storage_ids.media
    logs      = local.lab.storage_ids.logs
    local-lvm = "local-lvm"
  }

  # Mirrors .papita/iac.yaml vp-lab asset (Phase 1 stub until manage=true).
  vp_lab = {
    name      = "vp-lab"
    vmid      = 230
    cores     = 4
    memory_mb = 8192
    disk_gb   = 60
    storage   = "main"
    bridge    = "default"
    tags = [
      "project=piggies-vetpharma-track",
      "role=app",
      "env=lab",
    ]
  }

  bridge = local.vp_lab.bridge == "default" ? local.lab.default_bridge : local.vp_lab.bridge

  # GHCR images published by .github/workflows/docker-release.yml
  images = {
    backend  = "ghcr.io/elmorralito/piggies-vetpharma-track-backend:${var.image_tag}"
    frontend = "ghcr.io/elmorralito/piggies-vetpharma-track-frontend:${var.image_tag}"
  }
}

module "vp_lab" {
  source = "./modules/qemu-guest"

  vmid       = local.vp_lab.vmid
  name       = local.vp_lab.name
  node       = local.lab.entry_node
  bridge     = local.bridge
  storage    = local.storage_map[local.vp_lab.storage]
  cores      = local.vp_lab.cores
  memory_mb  = local.vp_lab.memory_mb
  disk_gb    = local.vp_lab.disk_gb
  tags       = local.vp_lab.tags
  manage     = var.manage
  clone_vmid = var.clone_vmid
}

output "cluster_name" {
  value = local.lab.cluster_name
}

output "contract_version" {
  value = try(local.lab.contract_version, "1")
}

output "live_reconciled" {
  value = local.lab.live_reconciled
}

output "planned_guest" {
  value = module.vp_lab.planned_guest
}

output "ghcr_images" {
  description = "Image refs for deploy/lab Compose on the guest."
  value       = local.images
}

output "runtime_hint" {
  description = "How containers land on the guest after the VM exists."
  value = {
    compose_path = "deploy/lab/compose.yaml"
    docs         = "deploy/lab/README.md"
    guest_vmid   = local.vp_lab.vmid
  }
}
