variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "region" {
  description = "Cloud Run region."
  type        = string
}

variable "domain" {
  description = "Domain name to map to the Cloud Run service."
  type        = string
}

variable "service_name" {
  description = "Cloud Run service name routed by this mapping."
  type        = string
}
