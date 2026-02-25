output "service_names" {
  value = module.local_pulse.service_names
}

output "service_urls" {
  value = module.local_pulse.service_urls
}

output "service_accounts" {
  value = module.local_pulse.service_accounts
}

output "lb_ip_address" {
  value = module.local_pulse.lb_ip_address
}

output "lb_managed_certificate_name" {
  value = module.local_pulse.lb_managed_certificate_name
}

output "admin_domain_resource_records" {
  value = module.local_pulse.admin_domain_resource_records
}

output "mcp_domain_resource_records" {
  value = module.local_pulse.mcp_domain_resource_records
}

output "artifact_registry_url" {
  value = module.local_pulse.artifact_registry_url
}
