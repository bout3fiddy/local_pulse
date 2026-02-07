variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "member" {
  description = "IAM member string (for example serviceAccount:foo@project.iam.gserviceaccount.com)."
  type        = string
}

variable "secret_names" {
  description = "Secret names to grant Secret Manager accessor on."
  type        = set(string)
}
