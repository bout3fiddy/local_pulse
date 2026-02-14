variable "project_id" {
  description = "GCP project ID for this environment."
  type        = string
}

variable "region" {
  description = "Primary region for Cloud Run and regional resources."
  type        = string
}

variable "environment" {
  description = "Environment name (for example: prod, staging)."
  type        = string
}

variable "labels" {
  description = "Global labels applied to supported resources."
  type        = map(string)
  default     = {}
}

variable "enable_project_services" {
  description = "Enable required Google APIs via Terraform."
  type        = bool
  default     = true
}

variable "enable_artifact_registry" {
  description = "Create Artifact Registry repository when true."
  type        = bool
  default     = true
}

variable "artifact_repository_id" {
  description = "Artifact Registry repository ID."
  type        = string
  default     = "localpulse"
}

variable "service_name_prefix" {
  description = "Prefix for Cloud Run service names (for example: staging-)."
  type        = string
  default     = ""
}

variable "service_account_prefix" {
  description = "Prefix for service account account_ids (for example: staging-)."
  type        = string
  default     = ""
}

variable "pubsub_push_service_account_id" {
  description = "Service account account_id used by Pub/Sub push OIDC."
  type        = string
  default     = "pubsub-push-sa"
}

variable "domain_names" {
  description = "Hostnames routed by the HTTPS load balancer."
  type        = list(string)
}

variable "site_url" {
  description = "Public site URL exposed to frontend runtime."
  type        = string
}

variable "enable_https_lb" {
  description = "Create HTTPS load balancer + URL map for frontend and ingestion."
  type        = bool
  default     = true
}

variable "lb_name_prefix" {
  description = "Prefix used for load balancer resource names."
  type        = string
  default     = "lp"
}

variable "ingestion_path_pattern" {
  description = "Path pattern routed to ingestion service."
  type        = string
  default     = "/ingestion/*"
}

variable "enable_seo_site_routing" {
  description = "Route configured SEO path patterns to the seo-site service."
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
  description = "Create Cloud Run domain mapping for admin analytics when admin_domain is set."
  type        = bool
  default     = true
}

variable "enable_admin_analytics" {
  description = "Deploy admin analytics Cloud Run service and related secret access."
  type        = bool
  default     = true
}

variable "admin_domain" {
  description = "Domain mapped to admin analytics Cloud Run service (null to disable)."
  type        = string
  default     = null
}

variable "cloud_run_deletion_protection" {
  description = "Apply deletion protection to Cloud Run services."
  type        = bool
  default     = true
}

variable "service_images" {
  description = "Optional image overrides keyed by service key: frontend, seo, ingestion, enrichment, model, admin."
  type        = map(string)
  default     = {}
}

variable "secret_versions" {
  description = "Optional secret version overrides keyed by secret name. Defaults to latest."
  type        = map(string)
  default     = {}
}

variable "admin_optional_secret_names" {
  description = "Additional secret names to expose to admin analytics as env vars with matching names."
  type        = set(string)
  default     = []
}

variable "frontend_optional_secret_names" {
  description = "Additional optional secret names to expose to frontend as env vars with matching names."
  type        = set(string)
  default     = []
}

variable "seo_site_optional_secret_names" {
  description = "Additional optional secret names to expose to seo-site as env vars with matching names."
  type        = set(string)
  default     = []
}

variable "seo_event_cache_ttl_seconds" {
  description = "Optional in-memory SEO payload cache TTL for seo-site (0 disables cache)."
  type        = number
  default     = 0
}

variable "enrichment_vision_secret_name" {
  description = "Secret name used by enrichment for vision model selection."
  type        = string
  default     = "MULTIMODAL_MODEL"
}

variable "gcs_bucket_name" {
  description = "GCS bucket name used by enrichment pipeline."
  type        = string
  default     = "localpulse-posters"
}

variable "supabase_storage_bucket" {
  description = "Supabase storage bucket used by ingestion."
  type        = string
  default     = "posters"
}

variable "storage_dir" {
  description = "Container-local storage path for temporary poster files."
  type        = string
  default     = "/app/storage/posters"
}

variable "enrichment_topic_name" {
  description = "Pub/Sub topic for ingestion->enrichment."
  type        = string
  default     = "poster-enrichment"
}

variable "enrichment_subscription_name" {
  description = "Pub/Sub push subscription name for enrichment."
  type        = string
  default     = "poster-enrichment-push"
}

variable "pubsub_audience" {
  description = "OIDC audience used by Pub/Sub push JWTs and enrichment verification."
  type        = string
  default     = null
}

variable "sscd_threshold" {
  description = "Image similarity dedupe threshold."
  type        = number
  default     = 0.9
}

variable "top_n_similar" {
  description = "Number of similar posters to return from model service."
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
  description = "Admin analytics default timezone."
  type        = string
  default     = "Europe/Amsterdam"
}

variable "admin_analytics_env_vars" {
  description = "Additional plain env vars passed to admin analytics."
  type        = map(string)
  default     = {}
}
