resource "google_cloud_run_domain_mapping" "this" {
  provider = google-beta

  project  = var.project_id
  location = var.region
  name     = var.domain

  metadata {
    namespace = var.project_id
  }

  spec {
    route_name = var.service_name
  }
}
