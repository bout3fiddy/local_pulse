locals {
  frontend_neg_name      = "${var.name_prefix}-frontend-neg"
  ingestion_neg_name     = "${var.name_prefix}-ingestion-neg"
  mcp_neg_name           = "${var.name_prefix}-mcp-neg"
  frontend_backend_name  = "${var.name_prefix}-frontend-backend"
  ingestion_backend_name = "${var.name_prefix}-ingestion-backend"
  mcp_backend_name       = "${var.name_prefix}-mcp-backend"
  url_map_name           = "${var.name_prefix}-url-map"
  http_redirect_map_name = "${var.name_prefix}-http-redirect-map"
  ssl_cert_name          = "${var.name_prefix}-cert"
  ip_name                = "${var.name_prefix}-lb-ip"
  https_proxy_name       = "${var.name_prefix}-https-proxy"
  https_fr_name          = "${var.name_prefix}-https-fr"
  http_proxy_name        = "${var.name_prefix}-http-proxy"
  http_fr_name           = "${var.name_prefix}-http-fr"
}

resource "google_compute_global_address" "this" {
  project = var.project_id
  name    = local.ip_name

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_compute_managed_ssl_certificate" "this" {
  project = var.project_id
  name    = local.ssl_cert_name

  managed {
    domains = var.domains
  }
}

resource "google_compute_region_network_endpoint_group" "frontend" {
  project               = var.project_id
  region                = var.region
  name                  = local.frontend_neg_name
  network_endpoint_type = "SERVERLESS"

  cloud_run {
    service = var.frontend_service_name
  }
}

resource "google_compute_region_network_endpoint_group" "ingestion" {
  project               = var.project_id
  region                = var.region
  name                  = local.ingestion_neg_name
  network_endpoint_type = "SERVERLESS"

  cloud_run {
    service = var.ingestion_service_name
  }
}

resource "google_compute_region_network_endpoint_group" "mcp" {
  project               = var.project_id
  region                = var.region
  name                  = local.mcp_neg_name
  network_endpoint_type = "SERVERLESS"

  cloud_run {
    service = var.mcp_service_name
  }
}

resource "google_compute_backend_service" "frontend" {
  project               = var.project_id
  name                  = local.frontend_backend_name
  protocol              = "HTTP"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  enable_cdn            = true

  cdn_policy {
    cache_mode = "USE_ORIGIN_HEADERS"

    cache_key_policy {
      include_host         = true
      include_protocol     = true
      include_query_string = true
    }
  }

  backend {
    group = google_compute_region_network_endpoint_group.frontend.id
  }
}

resource "google_compute_backend_service" "ingestion" {
  project               = var.project_id
  name                  = local.ingestion_backend_name
  protocol              = "HTTP"
  load_balancing_scheme = "EXTERNAL_MANAGED"

  backend {
    group = google_compute_region_network_endpoint_group.ingestion.id
  }
}

resource "google_compute_backend_service" "mcp" {
  project               = var.project_id
  name                  = local.mcp_backend_name
  protocol              = "HTTP"
  load_balancing_scheme = "EXTERNAL_MANAGED"

  backend {
    group = google_compute_region_network_endpoint_group.mcp.id
  }
}

resource "google_compute_url_map" "this" {
  project         = var.project_id
  name            = local.url_map_name
  default_service = google_compute_backend_service.frontend.id

  host_rule {
    hosts        = var.domains
    path_matcher = "local-pulse"
  }

  path_matcher {
    name            = "local-pulse"
    default_service = google_compute_backend_service.frontend.id

    path_rule {
      paths   = [var.ingestion_path_pattern]
      service = google_compute_backend_service.ingestion.id
    }

    path_rule {
      paths   = var.mcp_path_patterns
      service = google_compute_backend_service.mcp.id
    }
  }
}

resource "google_compute_target_https_proxy" "this" {
  project = var.project_id
  name    = local.https_proxy_name
  url_map = google_compute_url_map.this.id

  ssl_certificates = [google_compute_managed_ssl_certificate.this.id]
}

resource "google_compute_url_map" "http_redirect" {
  count = var.enable_http_redirect ? 1 : 0

  project = var.project_id
  name    = local.http_redirect_map_name

  default_url_redirect {
    https_redirect = true
    strip_query    = false
  }
}

resource "google_compute_target_http_proxy" "http_redirect" {
  count = var.enable_http_redirect ? 1 : 0

  project = var.project_id
  name    = local.http_proxy_name
  url_map = google_compute_url_map.http_redirect[0].id
}

resource "google_compute_global_forwarding_rule" "https" {
  project               = var.project_id
  name                  = local.https_fr_name
  target                = google_compute_target_https_proxy.this.id
  ip_address            = google_compute_global_address.this.address
  port_range            = "443"
  load_balancing_scheme = "EXTERNAL_MANAGED"
}

resource "google_compute_global_forwarding_rule" "http" {
  count = var.enable_http_redirect ? 1 : 0

  project               = var.project_id
  name                  = local.http_fr_name
  target                = google_compute_target_http_proxy.http_redirect[0].id
  ip_address            = google_compute_global_address.this.address
  port_range            = "80"
  load_balancing_scheme = "EXTERNAL_MANAGED"
}
