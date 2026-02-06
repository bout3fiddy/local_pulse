variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "accounts" {
  description = "Service account definitions keyed by short logical name."
  type = map(object({
    account_id    = string
    display_name  = string
    project_roles = set(string)
  }))
}
