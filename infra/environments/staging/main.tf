module "local_pulse" {
  source = "../../stacks/local_pulse"

  project_id                     = var.project_id
  region                         = var.region
  environment                    = var.environment
  labels                         = var.labels
  enable_project_services        = var.enable_project_services
  enable_artifact_registry       = var.enable_artifact_registry
  artifact_repository_id         = var.artifact_repository_id
  service_name_prefix            = var.service_name_prefix
  service_account_prefix         = var.service_account_prefix
  pubsub_push_service_account_id = var.pubsub_push_service_account_id
  domain_names                   = var.domain_names
  site_url                       = var.site_url
  enable_https_lb                = var.enable_https_lb
  enable_http_redirect           = var.enable_http_redirect
  lb_name_prefix                 = var.lb_name_prefix
  ingestion_path_pattern         = var.ingestion_path_pattern
  enable_admin_analytics         = var.enable_admin_analytics
  enable_admin_domain_mapping    = var.enable_admin_domain_mapping
  admin_domain                   = var.admin_domain
  cloud_run_deletion_protection  = var.cloud_run_deletion_protection
  frontend_min_instance_count    = var.frontend_min_instance_count
  service_images                 = var.service_images
  secret_versions                = var.secret_versions
  admin_optional_secret_names    = var.admin_optional_secret_names
  frontend_optional_secret_names = var.frontend_optional_secret_names
  enrichment_vision_secret_name  = var.enrichment_vision_secret_name
  gcs_bucket_name                = var.gcs_bucket_name
  supabase_storage_bucket        = var.supabase_storage_bucket
  storage_dir                    = var.storage_dir
  enrichment_topic_name          = var.enrichment_topic_name
  enrichment_subscription_name   = var.enrichment_subscription_name
  pubsub_audience                = var.pubsub_audience
  sscd_threshold                 = var.sscd_threshold
  top_n_similar                  = var.top_n_similar
  model_name                     = var.model_name
  embedding_dim                  = var.embedding_dim
  admin_timezone                 = var.admin_timezone
  admin_analytics_env_vars       = var.admin_analytics_env_vars

  providers = {
    google      = google
    google-beta = google-beta
  }
}
