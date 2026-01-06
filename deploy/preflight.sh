#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"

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
    if gcloud secrets describe "$secret_name" --project="$PROJECT_ID" >/dev/null 2>&1; then
        return 0
    fi
    return 1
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
require_command docker

gcloud auth list --filter="status:ACTIVE" --format="value(account)" >/dev/null 2>&1 || true

missing_secrets=()
missing_optional_secrets=()
missing_service_accounts=()

check_secrets_for_service() {
    local service="$1"
    shift
    local secrets=("$@")

    for secret in "${secrets[@]}"; do
        if ! check_secret_exists "$secret"; then
            missing_secrets+=("${secret} (${service})")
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
check_secrets_for_service "frontend" \
    SUPABASE_DATABASE_URL SUPABASE_URL SUPABASE_PUBLISHABLE_KEY SUPABASE_SECRET_KEY

check_secrets_for_service "ingestion" \
    SUPABASE_DATABASE_URL SUPABASE_URL SUPABASE_SECRET_KEY OPENROUTER_API_KEY UPLOAD_ALLOWED_EMAILS MODEL_SERVICE_URL

check_secrets_for_service "enrichment" \
    SUPABASE_DATABASE_URL BATCH_SIZE OPENROUTER_API_KEY GOOGLE_PLACES_API_KEY

check_secrets_for_service "model-service" \
    SUPABASE_DATABASE_URL

# Optional feature secrets
check_optional_secrets "enrichment" \
    SPOTIFY_CLIENT_ID SPOTIFY_CLIENT_SECRET TEXT_MODEL SCRAPER_MODEL MULTIMODAL_MODEL

# Service account checks (warn-only: deploy scripts can fall back)
for sa in "$FRONTEND_SA" "$INGESTION_SA" "$ENRICHMENT_SA" "$MODEL_SA"; do
    if ! check_service_account_exists "$sa"; then
        missing_service_accounts+=("$sa")
    fi
done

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

echo "✅ Required secrets present."

if [ ${#missing_optional_secrets[@]} -gt 0 ]; then
    echo "⚠️  Optional secrets missing (features will be disabled or use defaults):"
    for item in "${missing_optional_secrets[@]}"; do
        echo "  - $item"
    done
fi

if [ ${#missing_service_accounts[@]} -gt 0 ]; then
    echo "⚠️  Missing dedicated service accounts (deploy scripts will fall back to default compute SA):"
    for item in "${missing_service_accounts[@]}"; do
        echo "  - $item"
    done
    echo "Run deploy/setup-service-accounts.sh if you want dedicated SAs."
fi

echo "✅ Preflight complete."
