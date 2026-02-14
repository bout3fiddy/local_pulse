variable "project_id" {
  description = "GCP project ID."
  type        = string
}

variable "region" {
  description = "Region hosting the serverless NEGs."
  type        = string
}

variable "name_prefix" {
  description = "Resource prefix for LB resources."
  type        = string
}

variable "domains" {
  description = "Domains served by the HTTPS load balancer certificate and host rules."
  type        = list(string)
}

variable "frontend_service_name" {
  description = "Cloud Run frontend service name."
  type        = string
}

variable "astro_service_name" {
  description = "Cloud Run Astro SEO service name."
  type        = string
}

variable "ingestion_service_name" {
  description = "Cloud Run ingestion service name."
  type        = string
}

variable "ingestion_path_pattern" {
  description = "Path pattern routed to ingestion backend."
  type        = string
  default     = "/ingestion/*"
}

variable "seo_path_patterns" {
  description = "Path patterns routed to Astro SEO backend."
  type        = list(string)
  default = [
    "/events/*",
    "/robots.txt",
    "/sitemap.xml",
    "/sitemap-index.xml",
    "/sitemaps/*",
    "/indexnow-key.txt",
  ]
}
