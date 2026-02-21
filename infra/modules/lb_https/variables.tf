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

variable "ingestion_service_name" {
  description = "Cloud Run ingestion service name."
  type        = string
}

variable "mcp_service_name" {
  description = "Cloud Run MCP service name."
  type        = string
}

variable "ingestion_path_pattern" {
  description = "Path pattern routed to ingestion backend."
  type        = string
  default     = "/ingestion/*"
}

variable "mcp_path_patterns" {
  description = "Path patterns routed to MCP backend."
  type        = list(string)
  default     = ["/mcp", "/mcp/*"]
}

variable "enable_http_redirect" {
  description = "Create an HTTP (port 80) forwarding rule that redirects to HTTPS."
  type        = bool
  default     = true
}
