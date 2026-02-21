output "service_names" {
  description = "Cloud Run service names keyed by logical service."
  value = {
    frontend   = module.frontend.name
    ingestion  = module.ingestion_api.name
    enrichment = module.enrichment_worker.name
    model      = module.model_service.name
    mcp        = module.mcp_service.name
    admin      = var.enable_admin_analytics ? module.admin_analytics[0].name : null
  }
}

output "service_urls" {
  description = "Cloud Run service URLs keyed by logical service."
  value = {
    frontend   = module.frontend.url
    ingestion  = module.ingestion_api.url
    enrichment = module.enrichment_worker.url
    model      = module.model_service.url
    mcp        = module.mcp_service.url
    admin      = var.enable_admin_analytics ? module.admin_analytics[0].url : null
  }
}

output "service_accounts" {
  description = "Service account emails keyed by logical name."
  value       = module.service_accounts.emails
}

output "lb_ip_address" {
  description = "HTTPS load balancer IP when enabled."
  value       = var.enable_https_lb ? module.lb_https[0].ip_address : null
}

output "lb_managed_certificate_name" {
  description = "Managed certificate name when HTTPS LB is enabled."
  value       = var.enable_https_lb ? module.lb_https[0].managed_certificate_name : null
}

output "admin_domain_resource_records" {
  description = "DNS records required for admin Cloud Run domain mapping."
  value       = var.enable_admin_analytics && var.enable_admin_domain_mapping && var.admin_domain != null ? module.admin_domain_mapping[0].resource_records : []
}

output "mcp_domain_resource_records" {
  description = "DNS records required for MCP Cloud Run domain mapping."
  value       = var.enable_mcp_domain_mapping && var.mcp_domain != null ? module.mcp_domain_mapping[0].resource_records : []
}

output "artifact_registry_url" {
  description = "Artifact Registry docker base path."
  value       = var.enable_artifact_registry ? module.artifact_registry[0].repository_url : null
}
