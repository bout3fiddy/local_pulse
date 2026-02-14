variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "region" {
  description = "GCP region."
  type        = string
}

variable "environment" {
  description = "Environment slug."
  type        = string
  default     = "staging"
}

variable "labels" {
  description = "Global labels."
  type        = map(string)
  default     = {}
}

variable "enable_project_services" {
  description = "Enable required GCP APIs."
  type        = bool
  default     = true
}

variable "enable_artifact_registry" {
  description = "Create Artifact Registry repository."
  type        = bool
  default     = true
}

variable "artifact_repository_id" {
  description = "Artifact Registry repository ID."
  type        = string
  default     = "localpulse"
}

variable "service_name_prefix" {
  description = "Cloud Run service name prefix."
  type        = string
  default     = ""
}

variable "service_account_prefix" {
  description = "Service account account_id prefix."
  type        = string
  default     = ""
}

variable "pubsub_push_service_account_id" {
  description = "Pub/Sub push service account account_id suffix."
  type        = string
  default     = "pubsub-push-sa"
}

variable "domain_names" {
  description = "Hostnames served by HTTPS load balancer."
  type        = list(string)
}

variable "site_url" {
  description = "Public site URL."
  type        = string
}

variable "enable_https_lb" {
  description = "Create HTTPS load balancer resources."
  type        = bool
  default     = true
}

variable "lb_name_prefix" {
  description = "Prefix for HTTPS LB resources."
  type        = string
  default     = "lp"
}

variable "ingestion_path_pattern" {
  description = "Ingestion route path pattern."
  type        = string
  default     = "/ingestion/*"
}

variable "enable_seo_site_routing" {
  description = "Route configured SEO paths to the seo-site service."
  type        = bool
  default     = true
}

variable "seo_path_patterns" {
  description = "Path patterns routed to the seo-site service."
  type        = list(string)
  default = [
    "/events/*",
    "/__seo/revalidate",
  ]
}

variable "enable_admin_domain_mapping" {
  description = "Create Cloud Run admin domain mapping."
  type        = bool
  default     = true
}

variable "enable_admin_analytics" {
  description = "Deploy admin analytics resources."
  type        = bool
  default     = true
}

variable "admin_domain" {
  description = "Admin domain name."
  type        = string
  default     = null
}

variable "cloud_run_deletion_protection" {
  description = "Apply deletion protection to Cloud Run services."
  type        = bool
  default     = true
}

variable "service_images" {
  description = "Optional image overrides keyed by service key."
  type        = map(string)
  default     = {}
}

variable "secret_versions" {
  description = "Optional secret version overrides keyed by secret name."
  type        = map(string)
  default     = {}
}

variable "admin_optional_secret_names" {
  description = "Additional admin secret env vars (name must equal secret name)."
  type        = set(string)
  default     = []
}

variable "frontend_optional_secret_names" {
  description = "Additional frontend secret env vars (name must equal secret name)."
  type        = set(string)
  default     = []
}

variable "seo_site_optional_secret_names" {
  description = "Additional seo-site secret env vars (name must equal secret name)."
  type        = set(string)
  default     = []
}

variable "seo_event_cache_ttl_seconds" {
  description = "In-memory SEO event payload cache TTL in seconds (0 disables cache)."
  type        = number
  default     = 0
}

variable "enrichment_vision_secret_name" {
  description = "Enrichment vision model secret name."
  type        = string
  default     = "MULTIMODAL_MODEL"
}

variable "gcs_bucket_name" {
  description = "GCS bucket for poster media."
  type        = string
  default     = "localpulse-posters"
}

variable "supabase_storage_bucket" {
  description = "Supabase storage bucket name."
  type        = string
  default     = "posters"
}

variable "storage_dir" {
  description = "Container-local poster storage path."
  type        = string
  default     = "/app/storage/posters"
}

variable "enrichment_topic_name" {
  description = "Pub/Sub topic for enrichment triggers."
  type        = string
  default     = "poster-enrichment"
}

variable "enrichment_subscription_name" {
  description = "Pub/Sub push subscription for enrichment worker."
  type        = string
  default     = "poster-enrichment-push"
}

variable "pubsub_audience" {
  description = "OIDC audience used by Pub/Sub push tokens."
  type        = string
  default     = null
}

variable "sscd_threshold" {
  description = "Deduplication threshold."
  type        = number
  default     = 0.9
}

variable "top_n_similar" {
  description = "Top-N similar vectors for model lookup."
  type        = number
  default     = 5
}

variable "model_name" {
  description = "Embedding model name."
  type        = string
  default     = "mobilenet_v3_large"
}

variable "embedding_dim" {
  description = "Embedding dimension."
  type        = number
  default     = 960
}

variable "admin_timezone" {
  description = "Admin analytics timezone."
  type        = string
  default     = "Europe/Amsterdam"
}

variable "admin_analytics_env_vars" {
  description = "Additional plain environment variables for admin analytics."
  type        = map(string)
  default     = {}
}
