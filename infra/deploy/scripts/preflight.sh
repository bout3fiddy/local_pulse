#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"

usage() {
    cat <<EOF
Usage: ./infra/deploy/scripts/preflight.sh [options]

Options:
  --frontend        Check frontend secrets and service account
  --seo-site        Check seo-site secrets and service account
  --admin-analytics Check admin analytics secrets and service account
  --ingestion       Check ingestion secrets and service account
  --enrichment      Check enrichment secrets and service account
  --model-service   Check model service secrets and service account
  --all             Check all services (default)
  -h, --help        Show this help message
EOF
}

add_service() {
    local service="$1"
    for existing in "${selected_services[@]}"; do
        if [ "$existing" = "$service" ]; then
            return 0
        fi
    done
    selected_services+=("$service")
}

selected_services=()
while [ $# -gt 0 ]; do
    case "$1" in
        --frontend)
            add_service "frontend"
            ;;
        --seo-site)
            add_service "seo-site"
            ;;
        --admin-analytics)
            add_service "admin-analytics"
            ;;
        --ingestion)
            add_service "ingestion"
            ;;
        --enrichment)
            add_service "enrichment"
            ;;
        --model-service)
            add_service "model-service"
            ;;
        --all)
            selected_services=("frontend" "seo-site" "admin-analytics" "ingestion" "enrichment" "model-service")
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            usage
            exit 1
            ;;
    esac
    shift
done

if [ ${#selected_services[@]} -eq 0 ]; then
    selected_services=("frontend" "seo-site" "admin-analytics" "ingestion" "enrichment" "model-service")
fi

require_command() {
    local cmd="$1"
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "❌ Missing required command: $cmd"
        return 1
    fi
    return 0
}

check_gcloud_auth() {
    if ! gcloud auth list --filter="status:ACTIVE" --format="value(account)" | grep -q .; then
        echo "⚠️  No active gcloud auth detected. Run: gcloud auth login"
        return 1
    fi
    return 0
}

check_secret_exists() {
    local secret_name="$1"
    if $secrets_cache_loaded; then
        if printf '%s\n' "$secrets_cache" | grep -Fxq "$secret_name"; then
            return 0
        fi
        return 1
    fi
    if gcloud secrets describe "$secret_name" --project="$PROJECT_ID" >/dev/null 2>&1; then
        return 0
    fi
    return 1
}

check_secret_version_exists() {
    local secret_name="$1"
    local version
    version="$(secret_version_for "$secret_name")"

    # gcloud supports both numeric versions and aliases (including "latest").
    if gcloud secrets versions describe "${version}" --secret="${secret_name}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
        return 0
    fi
    return 1
}

load_secrets_cache() {
    echo "Fetching Secret Manager inventory..."
    secrets_cache="$(gcloud secrets list --project="$PROJECT_ID" --format="value(name)")"
    secrets_cache_loaded=true
}

check_service_account_exists() {
    local sa_email="$1"
    if gcloud iam service-accounts describe "$sa_email" --project="$PROJECT_ID" >/dev/null 2>&1; then
        return 0
    fi
    return 1
}

print_header() {
    echo "=========================================="
    echo "$1"
    echo "=========================================="
}

print_header "Preflight: Local Pulse Deploy"
print_config

require_command gcloud
# Docker is only required when we're building locally. Cloud Build / deploy-only
# paths can skip Docker entirely.
if [ "${SKIP_BUILD:-0}" != "1" ]; then
    require_command docker
fi
check_gcloud_auth

missing_secrets=()
missing_optional_secrets=()
missing_service_accounts=()
missing_secret_versions=()
secrets_cache_loaded=false
secrets_cache=""

has_service() {
    local target="$1"
    for service in "${selected_services[@]}"; do
        if [ "$service" = "$target" ]; then
            return 0
        fi
    done
    return 1
}

check_secrets_for_service() {
    local service="$1"
    shift
    local secrets=("$@")

    for secret in "${secrets[@]}"; do
        local version
        version="$(secret_version_for "$secret")"
        if ! check_secret_exists "$secret"; then
            missing_secrets+=("${secret} (${service})")
        elif ! check_secret_version_exists "$secret"; then
            missing_secret_versions+=("${secret}:${version} (${service})")
        fi
    done
}

check_optional_secrets() {
    local service="$1"
    shift
    local secrets=("$@")

    for secret in "${secrets[@]}"; do
        if ! check_secret_exists "$secret"; then
            missing_optional_secrets+=("${secret} (${service})")
        fi
    done
}

# Required secrets per service
load_secrets_cache
if has_service "frontend"; then
    check_secrets_for_service "frontend" \
        SUPABASE_DATABASE_URL SUPABASE_URL SUPABASE_PUBLISHABLE_KEY SUPABASE_SECRET_KEY SENTRY_DSN
    check_optional_secrets "frontend" \
        INDEXNOW_KEY SEO_REVALIDATE_TOKEN
fi

if has_service "seo-site"; then
    # seo-site has no required secrets; revalidate token is optional.
    check_optional_secrets "seo-site" \
        SEO_REVALIDATE_TOKEN
fi

if has_service "admin-analytics"; then
    check_secrets_for_service "admin-analytics" \
        SUPABASE_DATABASE_URL SUPABASE_URL SUPABASE_PUBLISHABLE_KEY SUPABASE_SECRET_KEY SENTRY_DSN
    check_optional_secrets "admin-analytics" \
        SENTRY_API_TOKEN GA4_ACCESS_TOKEN GCP_BILLING_ACCESS_TOKEN OPENROUTER_PROVISIONING_KEY
fi

if has_service "ingestion"; then
    check_secrets_for_service "ingestion" \
        SUPABASE_DATABASE_URL SUPABASE_URL SUPABASE_SECRET_KEY OPENROUTER_API_KEY MODEL_SERVICE_URL SENTRY_DSN
fi

if has_service "enrichment"; then
    check_secrets_for_service "enrichment" \
        SUPABASE_DATABASE_URL BATCH_SIZE OPENROUTER_API_KEY GOOGLE_PLACES_API_KEY \
        SPOTIFY_CLIENT_ID SPOTIFY_CLIENT_SECRET SOUNDCLOUD_CLIENT_ID SOUNDCLOUD_CLIENT_SECRET TEXT_MODEL SCRAPER_MODEL SENTRY_DSN
    if ! check_secret_exists "MULTIMODAL_MODEL"; then
        if ! check_secret_exists "VISION_MODEL"; then
            missing_secrets+=("MULTIMODAL_MODEL or VISION_MODEL (enrichment)")
        fi
    fi
fi

if has_service "model-service"; then
    check_secrets_for_service "model-service" \
        SUPABASE_DATABASE_URL SENTRY_DSN
fi

# Service account checks (warn-only: deploy scripts can fall back)
if has_service "frontend" && ! check_service_account_exists "$FRONTEND_SA"; then
    missing_service_accounts+=("$FRONTEND_SA")
fi
if has_service "seo-site" && ! check_service_account_exists "$SEO_SITE_SA"; then
    missing_service_accounts+=("$SEO_SITE_SA")
fi
if has_service "admin-analytics" && ! check_service_account_exists "$ADMIN_ANALYTICS_SA"; then
    missing_service_accounts+=("$ADMIN_ANALYTICS_SA")
fi
if has_service "ingestion" && ! check_service_account_exists "$INGESTION_SA"; then
    missing_service_accounts+=("$INGESTION_SA")
fi
if has_service "enrichment" && ! check_service_account_exists "$ENRICHMENT_SA"; then
    missing_service_accounts+=("$ENRICHMENT_SA")
fi
if has_service "model-service" && ! check_service_account_exists "$MODEL_SA"; then
    missing_service_accounts+=("$MODEL_SA")
fi

print_header "Preflight Results"

if [ ${#missing_secrets[@]} -gt 0 ]; then
    echo "❌ Missing required secrets:"
    for item in "${missing_secrets[@]}"; do
        echo "  - $item"
    done
    echo ""
    echo "Add secrets to Secret Manager before deploying."
    exit 1
fi

if [ ${#missing_secret_versions[@]} -gt 0 ]; then
    echo "❌ Missing required secret versions/aliases:"
    for item in "${missing_secret_versions[@]}"; do
        echo "  - $item"
    done
    echo ""
    echo "Create the alias/version before deploying (e.g. set Secret Manager version alias 'prod')."
    exit 1
fi

echo "✅ Required secrets present."

if [ ${#missing_optional_secrets[@]} -gt 0 ]; then
    echo "⚠️  Optional secrets missing (features will be disabled or use defaults):"
    for item in "${missing_optional_secrets[@]}"; do
        echo "  - $item"
    done
fi

if [ ${#missing_service_accounts[@]} -gt 0 ]; then
    if [ "${STRICT_SERVICE_ACCOUNTS:-1}" = "1" ]; then
        echo "❌ Missing dedicated service accounts (strict mode enabled):"
        for item in "${missing_service_accounts[@]}"; do
            echo "  - $item"
        done
        echo "Run Terraform apply for this environment to create required service accounts."
        exit 1
    else
        echo "⚠️  Missing dedicated service accounts (legacy fallback mode enabled):"
        for item in "${missing_service_accounts[@]}"; do
            echo "  - $item"
        done
        echo "Set STRICT_SERVICE_ACCOUNTS=1 to enforce dedicated service accounts."
    fi
fi

echo "✅ Preflight complete."
