output "domain" {
  description = "Mapped domain."
  value       = google_cloud_run_domain_mapping.this.name
}

output "resource_records" {
  description = "DNS records required for the mapping."
  value       = google_cloud_run_domain_mapping.this.status[0].resource_records
}
