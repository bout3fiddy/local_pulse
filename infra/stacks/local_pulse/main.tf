locals {
  project_services = toset([
    "artifactregistry.googleapis.com",
    "compute.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "pubsub.googleapis.com",
    "run.googleapis.com",
    "secretmanager.googleapis.com",
  ])

  service_names = {
    frontend   = "${var.service_name_prefix}frontend"
    ingestion  = "${var.service_name_prefix}ingestion-api"
    enrichment = "${var.service_name_prefix}enrichment-worker"
    model      = "${var.service_name_prefix}model-service"
    mcp        = "${var.service_name_prefix}mcp-service"
    admin      = "${var.service_name_prefix}admin-analytics"
  }

  service_account_ids = {
    frontend   = "${var.service_account_prefix}frontend-sa"
    ingestion  = "${var.service_account_prefix}ingestion-sa"
    enrichment = "${var.service_account_prefix}enrichment-sa"
    model      = "${var.service_account_prefix}model-service-sa"
    mcp        = "${var.service_account_prefix}mcp-service-sa"
    admin      = "${var.service_account_prefix}admin-analytics-sa"
    pubsub     = "${var.service_account_prefix}${var.pubsub_push_service_account_id}"
  }

  service_accounts = {
    frontend = {
      account_id    = local.service_account_ids.frontend
      display_name  = "${var.environment} frontend service"
      project_roles = toset([])
    }
    ingestion = {
      account_id    = local.service_account_ids.ingestion
      display_name  = "${var.environment} ingestion service"
      project_roles = toset(["roles/storage.objectCreator"])
    }
    enrichment = {
      account_id    = local.service_account_ids.enrichment
      display_name  = "${var.environment} enrichment service"
      project_roles = toset(["roles/storage.objectViewer"])
    }
    model = {
      account_id    = local.service_account_ids.model
      display_name  = "${var.environment} model service"
      project_roles = toset([])
    }
    mcp = {
      account_id    = local.service_account_ids.mcp
      display_name  = "${var.environment} mcp service"
      project_roles = toset([])
    }
    admin = {
      account_id    = local.service_account_ids.admin
      display_name  = "${var.environment} admin analytics service"
      project_roles = toset([])
    }
    pubsub_push = {
      account_id    = local.service_account_ids.pubsub
      display_name  = "${var.environment} pubsub push invoker"
      project_roles = toset([])
    }
  }

  default_service_images = {
    frontend   = "${var.region}-docker.pkg.dev/${var.project_id}/${var.artifact_repository_id}/frontend:latest"
    ingestion  = "${var.region}-docker.pkg.dev/${var.project_id}/${var.artifact_repository_id}/ingestion-api:latest"
    enrichment = "${var.region}-docker.pkg.dev/${var.project_id}/${var.artifact_repository_id}/enrichment-worker:latest"
    model      = "${var.region}-docker.pkg.dev/${var.project_id}/${var.artifact_repository_id}/model-service:latest"
    mcp        = "${var.region}-docker.pkg.dev/${var.project_id}/${var.artifact_repository_id}/mcp-service:latest"
    admin      = "${var.region}-docker.pkg.dev/${var.project_id}/${var.artifact_repository_id}/admin-analytics:latest"
  }

  service_images = merge(local.default_service_images, var.service_images)

  frontend_secret_names = toset([
    "SUPABASE_DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_PUBLISHABLE_KEY",
    "SUPABASE_SECRET_KEY",
    "SENTRY_DSN",
  ])
  frontend_all_secret_names = toset(concat(
    tolist(local.frontend_secret_names),
    tolist(var.frontend_optional_secret_names),
  ))

  ingestion_secret_names = toset([
    "SUPABASE_DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_SECRET_KEY",
    "OPENROUTER_API_KEY",
    "MODEL_SERVICE_URL",
    "SENTRY_DSN",
  ])

  enrichment_secret_names = toset([
    "SUPABASE_DATABASE_URL",
    "BATCH_SIZE",
    "OPENROUTER_API_KEY",
    "GOOGLE_PLACES_API_KEY",
    "SPOTIFY_CLIENT_ID",
    "SPOTIFY_CLIENT_SECRET",
    "SOUNDCLOUD_CLIENT_ID",
    "SOUNDCLOUD_CLIENT_SECRET",
    "TEXT_MODEL",
    "SCRAPER_MODEL",
    var.enrichment_vision_secret_name,
    "SENTRY_DSN",
  ])

  model_secret_names = toset([
    "SUPABASE_DATABASE_URL",
    "SENTRY_DSN",
  ])

  mcp_secret_names = toset([
    "SUPABASE_DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_SECRET_KEY",
    "MODEL_SERVICE_URL",
    "SENTRY_DSN",
  ])

  admin_secret_names = toset([
    "SUPABASE_DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_PUBLISHABLE_KEY",
    "SUPABASE_SECRET_KEY",
    "SENTRY_DSN",
  ])

  all_secret_names = toset(concat(
    tolist(local.frontend_all_secret_names),
    tolist(local.ingestion_secret_names),
    tolist(local.enrichment_secret_names),
    tolist(local.model_secret_names),
    tolist(local.mcp_secret_names),
    tolist(local.admin_secret_names),
    tolist(var.admin_optional_secret_names),
  ))

  secret_versions = merge(
    { for secret_name in local.all_secret_names : secret_name => "latest" },
    var.secret_versions,
  )

  pubsub_audience = coalesce(var.pubsub_audience, "https://${var.environment}.localpulse.pubsub")

  admin_env_vars = merge(
    {
      ADMIN_ANALYTICS_DIST_DIR = "apps/admin_platform/dist"
      ANALYTICS_TIMEZONE       = var.admin_timezone
    },
    var.admin_analytics_env_vars,
  )
}

resource "google_project_service" "required" {
  for_each = var.enable_project_services ? local.project_services : toset([])

  project                    = var.project_id
  service                    = each.value
  disable_on_destroy         = false
  disable_dependent_services = false
}

module "artifact_registry" {
  count = var.enable_artifact_registry ? 1 : 0

  source = "../../modules/artifact_registry"

  project_id    = var.project_id
  region        = var.region
  repository_id = var.artifact_repository_id

  depends_on = [google_project_service.required]
}

module "service_accounts" {
  source = "../../modules/service_accounts"

  project_id = var.project_id
  accounts   = local.service_accounts

  depends_on = [google_project_service.required]
}

module "frontend_secret_access" {
  source = "../../modules/secret_access"

  project_id   = var.project_id
  member       = "serviceAccount:${module.service_accounts.emails.frontend}"
  secret_names = local.frontend_all_secret_names
}

module "ingestion_secret_access" {
  source = "../../modules/secret_access"

  project_id   = var.project_id
  member       = "serviceAccount:${module.service_accounts.emails.ingestion}"
  secret_names = local.ingestion_secret_names
}

module "enrichment_secret_access" {
  source = "../../modules/secret_access"

  project_id   = var.project_id
  member       = "serviceAccount:${module.service_accounts.emails.enrichment}"
  secret_names = local.enrichment_secret_names
}

module "model_secret_access" {
  source = "../../modules/secret_access"

  project_id   = var.project_id
  member       = "serviceAccount:${module.service_accounts.emails.model}"
  secret_names = local.model_secret_names
}

module "mcp_secret_access" {
  source = "../../modules/secret_access"

  project_id   = var.project_id
  member       = "serviceAccount:${module.service_accounts.emails.mcp}"
  secret_names = local.mcp_secret_names
}

module "admin_secret_access" {
  count = var.enable_admin_analytics ? 1 : 0

  source = "../../modules/secret_access"

  project_id = var.project_id
  member     = "serviceAccount:${module.service_accounts.emails.admin}"
  secret_names = toset(concat(
    tolist(local.admin_secret_names),
    tolist(var.admin_optional_secret_names),
  ))
}

module "frontend" {
  source = "../../modules/cloud_run_service"

  project_id            = var.project_id
  region                = var.region
  name                  = local.service_names.frontend
  image                 = local.service_images.frontend
  service_account_email = module.service_accounts.emails.frontend
  allow_unauthenticated = true
  invoker_members       = toset([])
  min_instance_count    = var.frontend_min_instance_count
  max_instance_count    = 10
  concurrency           = 80
  timeout_seconds       = 300
  cpu                   = "1"
  memory                = "512Mi"
  labels                = var.labels
  deletion_protection   = var.cloud_run_deletion_protection
  env_vars = {
    SITE_URL       = var.site_url
    GCP_PROJECT_ID = var.project_id
  }
  secret_env_vars = {
    for secret_name in local.frontend_all_secret_names : secret_name => {
      secret  = secret_name
      version = local.secret_versions[secret_name]
    }
  }

  depends_on = [module.frontend_secret_access]
}

module "model_service" {
  source = "../../modules/cloud_run_service"

  project_id            = var.project_id
  region                = var.region
  name                  = local.service_names.model
  image                 = local.service_images.model
  service_account_email = module.service_accounts.emails.model
  allow_unauthenticated = false
  invoker_members = toset([
    "serviceAccount:${module.service_accounts.emails.ingestion}",
    "serviceAccount:${module.service_accounts.emails.mcp}",
  ])
  min_instance_count    = 0
  max_instance_count    = 5
  concurrency           = 80
  timeout_seconds       = 60
  cpu                   = "2"
  memory                = "2Gi"
  labels                = var.labels
  deletion_protection   = var.cloud_run_deletion_protection
  env_vars = {
    SSCD_THRESHOLD = tostring(var.sscd_threshold)
    TOP_N_SIMILAR  = tostring(var.top_n_similar)
    MODEL_NAME     = var.model_name
    EMBEDDING_DIM  = tostring(var.embedding_dim)
    GCP_PROJECT_ID = var.project_id
  }
  secret_env_vars = {
    for secret_name in local.model_secret_names : secret_name => {
      secret  = secret_name
      version = local.secret_versions[secret_name]
    }
  }

  depends_on = [module.model_secret_access]
}

module "mcp_service" {
  source = "../../modules/cloud_run_service"

  project_id            = var.project_id
  region                = var.region
  name                  = local.service_names.mcp
  image                 = local.service_images.mcp
  service_account_email = module.service_accounts.emails.mcp
  allow_unauthenticated = true
  invoker_members       = toset([])
  min_instance_count    = 0
  max_instance_count    = 10
  concurrency           = 80
  timeout_seconds       = 300
  cpu                   = "1"
  memory                = "512Mi"
  labels                = var.labels
  deletion_protection   = var.cloud_run_deletion_protection
  env_vars = {
    SITE_URL       = var.site_url
    GCP_PROJECT_ID = var.project_id
  }
  secret_env_vars = {
    for secret_name in local.mcp_secret_names : secret_name => {
      secret  = secret_name
      version = local.secret_versions[secret_name]
    }
  }

  depends_on = [module.mcp_secret_access]
}

module "ingestion_api" {
  source = "../../modules/cloud_run_service"

  project_id            = var.project_id
  region                = var.region
  name                  = local.service_names.ingestion
  image                 = local.service_images.ingestion
  service_account_email = module.service_accounts.emails.ingestion
  allow_unauthenticated = true
  invoker_members       = toset([])
  min_instance_count    = 0
  max_instance_count    = 10
  concurrency           = 80
  timeout_seconds       = 300
  cpu                   = "1"
  memory                = "512Mi"
  labels                = var.labels
  deletion_protection   = var.cloud_run_deletion_protection
  env_vars = {
    SUPABASE_STORAGE_BUCKET = var.supabase_storage_bucket
    GCP_PROJECT_ID          = var.project_id
    ENRICHMENT_TOPIC        = var.enrichment_topic_name
    SSCD_THRESHOLD          = tostring(var.sscd_threshold)
  }
  secret_env_vars = {
    for secret_name in local.ingestion_secret_names : secret_name => {
      secret  = secret_name
      version = local.secret_versions[secret_name]
    }
  }

  depends_on = [module.ingestion_secret_access]
}

module "enrichment_worker" {
  source = "../../modules/cloud_run_service"

  project_id            = var.project_id
  region                = var.region
  name                  = local.service_names.enrichment
  image                 = local.service_images.enrichment
  service_account_email = module.service_accounts.emails.enrichment
  allow_unauthenticated = false
  invoker_members = toset([
    "serviceAccount:${module.service_accounts.emails.ingestion}",
    "serviceAccount:${module.service_accounts.emails.pubsub_push}",
  ])
  min_instance_count  = 0
  max_instance_count  = 1
  concurrency         = 1
  timeout_seconds     = 3600
  cpu                 = "2"
  memory              = "4Gi"
  labels              = var.labels
  deletion_protection = var.cloud_run_deletion_protection
  env_vars = {
    GCS_BUCKET_NAME              = var.gcs_bucket_name
    STORAGE_DIR                  = var.storage_dir
    GCP_PROJECT_ID               = var.project_id
    PUBSUB_SERVICE_ACCOUNT_EMAIL = module.service_accounts.emails.pubsub_push
    PUBSUB_AUDIENCE              = local.pubsub_audience
  }
  secret_env_vars = {
    for secret_name in local.enrichment_secret_names : secret_name => {
      secret  = secret_name
      version = local.secret_versions[secret_name]
    }
  }

  depends_on = [module.enrichment_secret_access]
}

module "admin_analytics" {
  count = var.enable_admin_analytics ? 1 : 0

  source = "../../modules/cloud_run_service"

  project_id            = var.project_id
  region                = var.region
  name                  = local.service_names.admin
  image                 = local.service_images.admin
  service_account_email = module.service_accounts.emails.admin
  allow_unauthenticated = true
  invoker_members       = toset([])
  min_instance_count    = 0
  max_instance_count    = 5
  concurrency           = 50
  timeout_seconds       = 300
  cpu                   = "1"
  memory                = "512Mi"
  labels                = var.labels
  deletion_protection   = var.cloud_run_deletion_protection
  env_vars              = local.admin_env_vars
  secret_env_vars = merge(
    {
      for secret_name in local.admin_secret_names : secret_name => {
        secret  = secret_name
        version = local.secret_versions[secret_name]
      }
    },
    {
      for secret_name in var.admin_optional_secret_names : secret_name => {
        secret  = secret_name
        version = local.secret_versions[secret_name]
      }
    },
  )

  depends_on = [module.admin_secret_access]
}

module "pubsub_push" {
  source = "../../modules/pubsub_push"

  project_id                 = var.project_id
  topic_name                 = var.enrichment_topic_name
  subscription_name          = var.enrichment_subscription_name
  push_endpoint              = "${module.enrichment_worker.url}/pubsub-push"
  push_service_account_email = module.service_accounts.emails.pubsub_push
  push_audience              = local.pubsub_audience
  publisher_members = toset([
    "serviceAccount:${module.service_accounts.emails.ingestion}",
    "serviceAccount:${module.service_accounts.emails.mcp}",
  ])

  depends_on = [module.ingestion_api, module.enrichment_worker]
}

module "lb_https" {
  count = var.enable_https_lb ? 1 : 0

  source = "../../modules/lb_https"

  project_id             = var.project_id
  region                 = var.region
  name_prefix            = var.lb_name_prefix
  domains                = var.domain_names
  enable_http_redirect   = var.enable_http_redirect
  frontend_service_name  = module.frontend.name
  ingestion_service_name = module.ingestion_api.name
  mcp_service_name       = module.mcp_service.name
  ingestion_path_pattern = var.ingestion_path_pattern

  depends_on = [module.frontend, module.ingestion_api, module.mcp_service]
}

module "admin_domain_mapping" {
  count = var.enable_admin_analytics && var.enable_admin_domain_mapping && var.admin_domain != null ? 1 : 0

  source = "../../modules/cloud_run_domain_mapping"

  project_id   = var.project_id
  region       = var.region
  domain       = var.admin_domain
  service_name = module.admin_analytics[0].name

  providers = {
    google-beta = google-beta
  }
}

module "mcp_domain_mapping" {
  count = var.enable_mcp_domain_mapping && var.mcp_domain != null ? 1 : 0

  source = "../../modules/cloud_run_domain_mapping"

  project_id   = var.project_id
  region       = var.region
  domain       = var.mcp_domain
  service_name = module.mcp_service.name

  providers = {
    google-beta = google-beta
  }
}
