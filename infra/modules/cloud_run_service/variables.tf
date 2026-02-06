variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "region" {
  description = "Cloud Run region."
  type        = string
}

variable "name" {
  description = "Cloud Run service name."
  type        = string
}

variable "image" {
  description = "Container image reference used for bootstrap and drift-free service creation."
  type        = string
}

variable "service_account_email" {
  description = "Service account used by the Cloud Run service."
  type        = string
}

variable "allow_unauthenticated" {
  description = "Whether to grant allUsers run.invoker."
  type        = bool
}

variable "invoker_members" {
  description = "Additional IAM members that can invoke this Cloud Run service."
  type        = set(string)
  default     = []
}

variable "env_vars" {
  description = "Plaintext environment variables."
  type        = map(string)
  default     = {}
}

variable "secret_env_vars" {
  description = "Secret Manager-backed env vars keyed by env var name."
  type = map(object({
    secret  = string
    version = string
  }))
  default = {}
}

variable "min_instance_count" {
  description = "Minimum number of instances."
  type        = number
  default     = 0
}

variable "max_instance_count" {
  description = "Maximum number of instances."
  type        = number
}

variable "concurrency" {
  description = "Maximum concurrent requests per instance."
  type        = number
}

variable "timeout_seconds" {
  description = "Request timeout in seconds."
  type        = number
}

variable "cpu" {
  description = "CPU limit (for example: 1, 2)."
  type        = string
}

variable "memory" {
  description = "Memory limit (for example: 512Mi, 2Gi)."
  type        = string
}

variable "labels" {
  description = "Cloud Run labels."
  type        = map(string)
  default     = {}
}

variable "deletion_protection" {
  description = "Whether to protect service from accidental deletion via Terraform."
  type        = bool
  default     = true
}
