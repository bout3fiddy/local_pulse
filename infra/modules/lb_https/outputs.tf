output "ip_address" {
  description = "Reserved global IP address for the HTTPS load balancer."
  value       = google_compute_global_address.this.address
}

output "url_map_name" {
  description = "URL map name."
  value       = google_compute_url_map.this.name
}

output "managed_certificate_name" {
  description = "Managed SSL certificate name."
  value       = google_compute_managed_ssl_certificate.this.name
}
