variable "use_fixture" {
  type        = bool
  description = "Use spoke_contract.fixture.json instead of MinIO remote state."
  default     = true
}

variable "use_remote_state" {
  type        = bool
  description = "Read hub spoke_contract from MinIO. Mutually exclusive with use_fixture in practice."
  default     = false
}

variable "hub_state_bucket" {
  type    = string
  default = "papita-tfstate"
}

variable "hub_state_key" {
  type    = string
  default = "proxmox-lab/lab/terraform.tfstate"
}

variable "minio_endpoint" {
  type        = string
  description = "S3 API endpoint (Tailscale or LAN)."
  default     = "http://100.81.26.61:9000"
}

variable "proxmox_endpoint" {
  type    = string
  default = null
}

variable "manage" {
  type        = bool
  description = "When true, create the qemu guest (requires clone_vmid + Proxmox token)."
  default     = false
}

variable "clone_vmid" {
  type        = number
  description = "Lab template VMID to full-clone when manage=true."
  default     = null
}

variable "image_tag" {
  type        = string
  description = "GHCR tag for backend/frontend images (semver or latest)."
  default     = "latest"
}
