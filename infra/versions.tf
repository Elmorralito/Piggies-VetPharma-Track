terraform {
  required_version = ">= 1.9.0"

  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "~> 0.73.0"
    }
  }
}

# Optional client state backend (live MinIO). Fixture mode uses -backend=false.
# terraform {
#   backend "s3" {}
# }
