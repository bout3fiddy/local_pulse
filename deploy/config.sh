#!/bin/bash
# Centralized configuration for Local Pulse deployments
# Source this file in all deploy scripts: source "$(dirname "$0")/config.sh"
#
# All values can be overridden via environment variables:
#   PROJECT_ID=my-project ./deploy/frontend.sh

# =============================================================================
# GCP Configuration
# =============================================================================
export PROJECT_ID="${PROJECT_ID:-localpulse-469114}"
export REGION="${REGION:-europe-west1}"

# =============================================================================
# Container Registry
# =============================================================================
export REGISTRY="${REGISTRY:-europe-west1-docker.pkg.dev/${PROJECT_ID}/localpulse}"
export BASE_IMAGE="${REGISTRY}/base:python-3.11"

# =============================================================================
# Service Names
# =============================================================================
export FRONTEND_SERVICE="frontend"
export INGESTION_SERVICE="ingestion-api"
export ENRICHMENT_SERVICE="enrichment-worker"
export MODEL_SERVICE="model-service"

# =============================================================================
# Storage
# =============================================================================
export GCS_BUCKET_NAME="${GCS_BUCKET_NAME:-localpulse-posters}"
export SUPABASE_STORAGE_BUCKET="${SUPABASE_STORAGE_BUCKET:-posters}"
export STORAGE_DIR="${STORAGE_DIR:-/app/storage/posters}"

# =============================================================================
# Service Accounts (dedicated per service for least privilege)
# =============================================================================
export FRONTEND_SA="${FRONTEND_SA:-frontend-sa@${PROJECT_ID}.iam.gserviceaccount.com}"
export INGESTION_SA="${INGESTION_SA:-ingestion-sa@${PROJECT_ID}.iam.gserviceaccount.com}"
export ENRICHMENT_SA="${ENRICHMENT_SA:-enrichment-sa@${PROJECT_ID}.iam.gserviceaccount.com}"
export MODEL_SA="${MODEL_SA:-model-service-sa@${PROJECT_ID}.iam.gserviceaccount.com}"

# Default compute SA (fallback if dedicated SAs don't exist yet)
export DEFAULT_COMPUTE_SA="940133235587-compute@developer.gserviceaccount.com"

# =============================================================================
# Model Service Configuration
# =============================================================================
export SIMILARITY_THRESHOLD="${SIMILARITY_THRESHOLD:-0.90}"
export TOP_N_SIMILAR="${TOP_N_SIMILAR:-5}"
export MODEL_NAME="${MODEL_NAME:-mobilenet_v3_large}"
export EMBEDDING_DIM="${EMBEDDING_DIM:-960}"

# =============================================================================
# Site Configuration
# =============================================================================
export SITE_URL="${SITE_URL:-https://localpulse.nl}"

# =============================================================================
# Helper function to check if a service account exists
# =============================================================================
service_account_exists() {
    local sa_email="$1"
    gcloud iam service-accounts describe "$sa_email" --project="$PROJECT_ID" &>/dev/null
}

# =============================================================================
# Helper function to get the appropriate service account
# Falls back to default compute SA if dedicated SA doesn't exist
# =============================================================================
get_service_account() {
    local sa_email="$1"
    if service_account_exists "$sa_email"; then
        echo "$sa_email"
    else
        echo "$DEFAULT_COMPUTE_SA"
    fi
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
    echo "REGISTRY:       ${REGISTRY}"
    echo "GCS_BUCKET:     ${GCS_BUCKET_NAME}"
    echo "=========================================="
}

# =============================================================================
# Aggressive Docker cleanup (always run after deploy scripts)
# =============================================================================
cleanup_docker() {
    set +e
    echo ""
    echo "🧹 Cleaning up local Docker resources..."
    if command -v docker >/dev/null 2>&1; then
        containers=$(docker ps -aq 2>/dev/null)
        if [ -n "$containers" ]; then
            docker rm -f $containers >/dev/null 2>&1
        fi
        docker image prune -af --filter "label!=keep" >/dev/null 2>&1
        docker builder prune -af >/dev/null 2>&1
        docker buildx prune -af >/dev/null 2>&1
    fi
}
