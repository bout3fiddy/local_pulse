#!/bin/bash
# Centralized configuration for Local Pulse deployments
# Source this file in all deploy scripts: source "$(dirname "$0")/config.sh"
#
# All values can be overridden via environment variables:
#   PROJECT_ID=my-project ./infra/deploy/scripts/frontend.sh

# =============================================================================
# GCP Configuration
# =============================================================================
export PROJECT_ID="${PROJECT_ID:-localpulse-469114}"
export REGION="${REGION:-europe-west1}"

# =============================================================================
# Container Registry
# =============================================================================
export AR_REPO="${AR_REPO:-localpulse}"
export REGISTRY="${REGISTRY:-${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}}"
export BASE_IMAGE="${REGISTRY}/base:python-3.14"

# =============================================================================
# Docker image labeling (used for deploy cleanup)
# =============================================================================
export DOCKER_DEPLOY_LABEL="${DOCKER_DEPLOY_LABEL:-localpulse.deploy=true}"

# =============================================================================
# Service Names
# =============================================================================
export FRONTEND_SERVICE="${FRONTEND_SERVICE:-frontend}"
export ADMIN_ANALYTICS_SERVICE="${ADMIN_ANALYTICS_SERVICE:-admin-analytics}"
export INGESTION_SERVICE="${INGESTION_SERVICE:-ingestion-api}"
export ENRICHMENT_SERVICE="${ENRICHMENT_SERVICE:-enrichment-worker}"
export MODEL_SERVICE="${MODEL_SERVICE:-model-service}"
export MCP_SERVICE="${MCP_SERVICE:-mcp-service}"

# =============================================================================
# Docker Image Repositories
# =============================================================================
#
# Cloud Run service names may be prefixed for staging (e.g., staging-frontend),
# but we generally want to reuse the same container image repositories across
# environments to avoid duplicate "staging-* images". These defaults are the
# canonical (unprefixed) repos.
export FRONTEND_IMAGE_REPO="${FRONTEND_IMAGE_REPO:-frontend}"
export ADMIN_ANALYTICS_IMAGE_REPO="${ADMIN_ANALYTICS_IMAGE_REPO:-admin-analytics}"
export INGESTION_IMAGE_REPO="${INGESTION_IMAGE_REPO:-ingestion-api}"
export ENRICHMENT_IMAGE_REPO="${ENRICHMENT_IMAGE_REPO:-enrichment-worker}"
export MODEL_IMAGE_REPO="${MODEL_IMAGE_REPO:-model-service}"
export MCP_IMAGE_REPO="${MCP_IMAGE_REPO:-mcp-service}"

# =============================================================================
# Storage
# =============================================================================
export GCS_BUCKET_NAME="${GCS_BUCKET_NAME:-localpulse-posters}"
export SUPABASE_STORAGE_BUCKET="${SUPABASE_STORAGE_BUCKET:-posters}"
export STORAGE_DIR="${STORAGE_DIR:-/app/storage/posters}"
export ENRICHMENT_TOPIC="${ENRICHMENT_TOPIC:-poster-enrichment}"
export PUBSUB_PUSH_SA_NAME="${PUBSUB_PUSH_SA_NAME:-pubsub-push-sa}"
export PUBSUB_PUSH_SA_EMAIL="${PUBSUB_PUSH_SA_EMAIL:-${PUBSUB_PUSH_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com}"
export PUBSUB_AUDIENCE="${PUBSUB_AUDIENCE:-}"

# =============================================================================
# Service Accounts (dedicated per service for least privilege)
# =============================================================================
export FRONTEND_SA="${FRONTEND_SA:-frontend-sa@${PROJECT_ID}.iam.gserviceaccount.com}"
export ADMIN_ANALYTICS_SA="${ADMIN_ANALYTICS_SA:-admin-analytics-sa@${PROJECT_ID}.iam.gserviceaccount.com}"
export INGESTION_SA="${INGESTION_SA:-ingestion-sa@${PROJECT_ID}.iam.gserviceaccount.com}"
export ENRICHMENT_SA="${ENRICHMENT_SA:-enrichment-sa@${PROJECT_ID}.iam.gserviceaccount.com}"
export MODEL_SA="${MODEL_SA:-model-service-sa@${PROJECT_ID}.iam.gserviceaccount.com}"
export MCP_SA="${MCP_SA:-mcp-service-sa@${PROJECT_ID}.iam.gserviceaccount.com}"
export STRICT_SERVICE_ACCOUNTS="${STRICT_SERVICE_ACCOUNTS:-1}"

# Default compute SA (legacy fallback only when STRICT_SERVICE_ACCOUNTS=0)
if [ -z "${DEFAULT_COMPUTE_SA:-}" ]; then
    _project_number=""
    if command -v gcloud >/dev/null 2>&1; then
        _project_number="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)' 2>/dev/null || true)"
    fi
    if [ -n "${_project_number}" ]; then
        export DEFAULT_COMPUTE_SA="${_project_number}-compute@developer.gserviceaccount.com"
    else
        export DEFAULT_COMPUTE_SA="940133235587-compute@developer.gserviceaccount.com"
    fi
fi

# =============================================================================
# Model Service Configuration
# =============================================================================
export SSCD_THRESHOLD="${SSCD_THRESHOLD:-0.90}"
export TOP_N_SIMILAR="${TOP_N_SIMILAR:-5}"
export MODEL_NAME="${MODEL_NAME:-mobilenet_v3_large}"
export EMBEDDING_DIM="${EMBEDDING_DIM:-960}"

# =============================================================================
# Site Configuration
# =============================================================================
export SITE_URL="${SITE_URL:-https://localpulse.nl}"
export SEO_EVENT_CACHE_TTL_SECONDS="${SEO_EVENT_CACHE_TTL_SECONDS:-0}"

# =============================================================================
# Runtime environment label for application config
# =============================================================================
runtime_environment_label() {
    local deploy_env="${DEPLOY_ENVIRONMENT:-}"
    case "${deploy_env}" in
        prod|production)
            echo "production"
            ;;
        staging)
            echo "staging"
            ;;
        dev|development|local|test|testing|"")
            echo "development"
            ;;
        *)
            echo "${deploy_env}"
            ;;
    esac
}
export APP_ENVIRONMENT="${APP_ENVIRONMENT:-$(runtime_environment_label)}"

# =============================================================================
# Cloud Run runtime defaults (deploy-script source of truth)
# =============================================================================
if [ -z "${FRONTEND_MIN_INSTANCES:-}" ]; then
    if [ "${DEPLOY_ENVIRONMENT:-}" = "staging" ]; then
        export FRONTEND_MIN_INSTANCES="0"
    else
        export FRONTEND_MIN_INSTANCES="1"
    fi
fi
export FRONTEND_MAX_INSTANCES="${FRONTEND_MAX_INSTANCES:-10}"
export FRONTEND_CONCURRENCY="${FRONTEND_CONCURRENCY:-80}"

export INGESTION_MIN_INSTANCES="${INGESTION_MIN_INSTANCES:-0}"
export INGESTION_MAX_INSTANCES="${INGESTION_MAX_INSTANCES:-10}"
export INGESTION_CONCURRENCY="${INGESTION_CONCURRENCY:-80}"

export ENRICHMENT_MIN_INSTANCES="${ENRICHMENT_MIN_INSTANCES:-0}"
export ENRICHMENT_MAX_INSTANCES="${ENRICHMENT_MAX_INSTANCES:-1}"
export ENRICHMENT_CONCURRENCY="${ENRICHMENT_CONCURRENCY:-1}"

export MODEL_MIN_INSTANCES="${MODEL_MIN_INSTANCES:-0}"
export MODEL_MAX_INSTANCES="${MODEL_MAX_INSTANCES:-5}"
export MODEL_CONCURRENCY="${MODEL_CONCURRENCY:-80}"

if [ -z "${MCP_MIN_INSTANCES:-}" ]; then
    if [ "${DEPLOY_ENVIRONMENT:-}" = "staging" ]; then
        export MCP_MIN_INSTANCES="0"
    else
        export MCP_MIN_INSTANCES="1"
    fi
fi
export MCP_MAX_INSTANCES="${MCP_MAX_INSTANCES:-10}"
export MCP_CONCURRENCY="${MCP_CONCURRENCY:-80}"

export ADMIN_MIN_INSTANCES="${ADMIN_MIN_INSTANCES:-0}"
export ADMIN_MAX_INSTANCES="${ADMIN_MAX_INSTANCES:-5}"
export ADMIN_CONCURRENCY="${ADMIN_CONCURRENCY:-50}"

export FRONTEND_CPU_THROTTLING="${FRONTEND_CPU_THROTTLING:-1}"
export INGESTION_CPU_THROTTLING="${INGESTION_CPU_THROTTLING:-1}"
export ENRICHMENT_CPU_THROTTLING="${ENRICHMENT_CPU_THROTTLING:-1}"
export MODEL_CPU_THROTTLING="${MODEL_CPU_THROTTLING:-1}"
export MCP_CPU_THROTTLING="${MCP_CPU_THROTTLING:-1}"
export ADMIN_CPU_THROTTLING="${ADMIN_CPU_THROTTLING:-1}"
export MCP_CPU_BOOST="${MCP_CPU_BOOST:-1}"

# =============================================================================
# Secret versioning
# =============================================================================
#
# IMPORTANT:
# - Secret Manager "latest" is mutable: creating a new secret version changes what
#   "latest" points to.
# - In shared projects (prod + staging), preview workflows may create new secret
#   versions. If prod services reference "latest", they can pick up preview values
#   on restart/scale/redeploy.
# - Prefer an explicit alias for production, e.g. version alias "prod".
#
_default_secret_version="latest"
if [ -z "${DEPLOY_ENVIRONMENT:-}" ] || [ "${DEPLOY_ENVIRONMENT}" = "prod" ]; then
    _default_secret_version="prod"
fi
export SECRET_VERSION_DEFAULT="${SECRET_VERSION_DEFAULT:-${_default_secret_version}}"

# =============================================================================
# Deploy directory (for shared scripts)
# =============================================================================
DEPLOY_CONFIG_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# =============================================================================
# Helper function to check if a service account exists
# =============================================================================
service_account_exists() {
    local sa_email="$1"
    gcloud iam service-accounts describe "$sa_email" --project="$PROJECT_ID" &>/dev/null
}

# =============================================================================
# Helper function to get the appropriate service account
# Enforces dedicated SAs by default; fallback only in legacy mode
# =============================================================================
get_service_account() {
    local sa_email="$1"
    if service_account_exists "$sa_email"; then
        echo "$sa_email"
        return 0
    fi

    if [ "${STRICT_SERVICE_ACCOUNTS}" = "1" ]; then
        echo "❌ Missing required service account: ${sa_email}" >&2
        echo "   Run Terraform apply for this environment or set STRICT_SERVICE_ACCOUNTS=0 for legacy fallback." >&2
        return 1
    else
        echo "$DEFAULT_COMPUTE_SA"
        return 0
    fi
}

# =============================================================================
# Secret helpers
# =============================================================================
secret_version_for() {
    local secret_name="$1"
    local override_var_name="SECRET_VERSION_${secret_name//[^A-Za-z0-9_]/_}"
    local override_value="${!override_var_name:-}"
    if [ -n "${override_value}" ]; then
        echo "${override_value}"
        return
    fi
    echo "${SECRET_VERSION_DEFAULT}"
}

secret_ref() {
    local secret_name="$1"
    local env_var_name="${2:-$1}"
    local secret_version
    secret_version="$(secret_version_for "$secret_name")"
    echo "${env_var_name}=${secret_name}:${secret_version}"
}

secret_exists() {
    local secret_name="$1"
    gcloud secrets describe "$secret_name" --project="$PROJECT_ID" >/dev/null 2>&1
}

# =============================================================================
# Ensure current user can act as the service account
# =============================================================================
ensure_act_as_permission() {
    local sa_email="$1"
    local active_user
    active_user=$(gcloud auth list --filter="status:ACTIVE" --format="value(account)" | head -n 1)
    if [ -z "$active_user" ]; then
        echo "⚠️  No active gcloud account found; skipping iam.serviceAccountUser binding."
        return 0
    fi
    echo "Ensuring ${active_user} can act as ${sa_email}..."
    gcloud iam service-accounts add-iam-policy-binding "$sa_email" \
        --member="user:${active_user}" \
        --role="roles/iam.serviceAccountUser" \
        --project="${PROJECT_ID}" \
        --quiet >/dev/null 2>&1 || \
        echo "Note: Unable to grant iam.serviceAccountUser on ${sa_email}. Check IAM permissions."
}

# =============================================================================
# Print configuration (useful for debugging)
# =============================================================================
print_config() {
    echo "=========================================="
    echo "Deployment Configuration"
    echo "=========================================="
    echo "PROJECT_ID:     ${PROJECT_ID}"
    echo "REGION:         ${REGION}"
    echo "ENVIRONMENT:    ${APP_ENVIRONMENT}"
    echo "REGISTRY:       ${REGISTRY}"
    echo "GCS_BUCKET:     ${GCS_BUCKET_NAME}"
    echo "=========================================="
}

# =============================================================================
# Label-scoped Docker cleanup (always run after deploy scripts)
# =============================================================================
cleanup_docker() {
    set +e
    if [ "${SKIP_BUILD:-0}" = "1" ]; then
        # When we skip builds (e.g., promote), we shouldn't be pruning locally.
        return 0
    fi
    echo ""
    echo "🧹 Cleaning up local Docker images (label-scoped)..."
    if command -v docker >/dev/null 2>&1; then
        docker image prune -af --filter "label=${DOCKER_DEPLOY_LABEL}" >/dev/null 2>&1
    fi
}

# =============================================================================
# Ensure Artifact Registry cleanup policy exists
# =============================================================================
ensure_artifact_cleanup_policy() {
    local repo_name
    local location

    repo_name="${AR_REPO:-localpulse}"
    location="${LOCATION:-${REGION}}"

    if ! gcloud artifacts repositories describe "$repo_name" \
        --project="$PROJECT_ID" \
        --location="$location" >/dev/null 2>&1; then
        echo "⚠️  Artifact Registry repo '${repo_name}' not found in ${location}; skipping cleanup policy."
        return 0
    fi

    echo "Applying Artifact Registry cleanup policy for ${repo_name}..."
    DRY_RUN=0 AR_REPO="$repo_name" LOCATION="$location" "${DEPLOY_CONFIG_DIR}/cleanup-artifacts.sh"
}
