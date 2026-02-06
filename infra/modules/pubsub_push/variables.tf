variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "topic_name" {
  description = "Pub/Sub topic name."
  type        = string
}

variable "subscription_name" {
  description = "Pub/Sub push subscription name."
  type        = string
}

variable "push_endpoint" {
  description = "Push endpoint URL."
  type        = string
}

variable "push_service_account_email" {
  description = "Service account email used by Pub/Sub push OIDC token."
  type        = string
}

variable "push_audience" {
  description = "Audience configured for Pub/Sub push OIDC tokens."
  type        = string
}

variable "publisher_members" {
  description = "IAM members that should have publisher access on the topic."
  type        = set(string)
  default     = []
}

variable "ack_deadline_seconds" {
  description = "Subscription ack deadline."
  type        = number
  default     = 30
}

variable "message_retention_duration" {
  description = "Subscription message retention duration."
  type        = string
  default     = "604800s"
}
