#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
if [ -f "${ROOT_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --admin-analytics
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${ADMIN_ANALYTICS_SERVICE}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${SERVICE_NAME}:${IMAGE_TAG}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi

ALLOWLIST_VALUE="${ANALYTICS_ADMIN_ALLOWLIST:-${ADMIN_ANALYTICS_ALLOWLIST:-}}"
ALLOWLIST_ENV_NAME="ANALYTICS_ADMIN_ALLOWLIST"
if [ -z "${ANALYTICS_ADMIN_ALLOWLIST:-}" ] && [ -n "${ADMIN_ANALYTICS_ALLOWLIST:-}" ]; then
  ALLOWLIST_ENV_NAME="ADMIN_ANALYTICS_ALLOWLIST"
fi
ALLOWLIST_SECRET_NAME="ANALYTICS_ADMIN_ALLOWLIST"
ALLOWLIST_SECRET_EXISTS=false
if gcloud secrets describe "${ALLOWLIST_SECRET_NAME}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  ALLOWLIST_SECRET_EXISTS=true
fi
if [ -z "${ALLOWLIST_VALUE}" ] && [ "${ALLOWLIST_SECRET_EXISTS}" != "true" ]; then
  echo "ERROR: Analytics admin allowlist not configured."
  echo "Set ${ALLOWLIST_ENV_NAME} or create Secret Manager secret ${ALLOWLIST_SECRET_NAME}."
  exit 1
fi
if [ "${ALLOWLIST_SECRET_EXISTS}" = "true" ]; then
  ALLOWLIST_VALUE=""
fi

echo "Building and deploying admin analytics..."

docker buildx build --platform linux/amd64 \
  --label "${DOCKER_DEPLOY_LABEL}" \
  -t ${IMAGE_NAME} \
  -f infra/deploy/dockerfiles/Dockerfile.admin_analytics . \
  --build-arg BASE_IMAGE="${BASE_IMAGE}" \
  --push --provenance=false

echo "Deploying to Cloud Run..."

ADMIN_ANALYTICS_SA_TO_USE=$(get_service_account "$ADMIN_ANALYTICS_SA")
ensure_act_as_permission "$ADMIN_ANALYTICS_SA_TO_USE"

ENV_VARS="ADMIN_ANALYTICS_DIST_DIR=apps/admin_platform/dist,ANALYTICS_TIMEZONE=${ANALYTICS_TIMEZONE:-Europe/Amsterdam}"
if [ -n "${ALLOWLIST_VALUE}" ]; then
  ENV_VARS="${ENV_VARS},${ALLOWLIST_ENV_NAME}=${ALLOWLIST_VALUE}"
fi

append_env_var() {
  local name="$1"
  local value="$2"
  if [ -n "${value}" ]; then
    ENV_VARS="${ENV_VARS},${name}=${value}"
  fi
}

SENTRY_ORG_SLUG_VALUE="${SENTRY_ORG_SLUG:-${SENTRY_ORG:-}}"
SENTRY_PROJECT_SLUG_VALUE="${SENTRY_PROJECT_SLUG:-${SENTRY_PROJECT:-}}"
GA4_PROPERTY_VALUE="${GA4_PROPERTY_ID:-${GA4_PROPERTY:-}}"
GCP_BILLING_PROJECT_VALUE="${GCP_BILLING_PROJECT_ID:-${BQ_BILLING_PROJECT_ID:-}}"
GCP_PROJECT_VALUE="${GCP_PROJECT_ID:-${GCP_PROJECT:-${GCLOUD_PROJECT:-${GOOGLE_CLOUD_PROJECT:-}}}}"
GCP_BILLING_DATASET_VALUE="${GCP_BILLING_DATASET:-${BQ_BILLING_DATASET:-}}"
GCP_BILLING_TABLE_VALUE="${GCP_BILLING_TABLE:-${BQ_BILLING_TABLE:-}}"
GCP_BILLING_ACCOUNT_VALUE="${GCP_BILLING_ACCOUNT_ID:-${BILLING_ACCOUNT_ID:-}}"
OPENROUTER_ANALYTICS_DAYS_VALUE="${OPENROUTER_ANALYTICS_DAYS:-${OPENROUTER_ACTIVITY_DAYS:-}}"
OPENROUTER_ANALYTICS_BASE_VALUE="${OPENROUTER_ANALYTICS_BASE_URL:-${OPENROUTER_ACTIVITY_URL:-}}"
FIXED_COST_CURSOR_BUGBOT_VALUE="${FIXED_COST_CURSOR_BUGBOT_MONTHLY_USD:-60}"
FIXED_COST_OPENAI_CODEX_VALUE="${FIXED_COST_OPENAI_CODEX_MONTHLY_EUR:-229}"

require_env_var() {
  local name="$1"
  local value="$2"
  if [ -z "${value}" ]; then
    echo "ERROR: ${name} is required for admin analytics external ingest."
    exit 1
  fi
}

require_env_var "SENTRY_ORG_SLUG" "${SENTRY_ORG_SLUG_VALUE}"
require_env_var "SENTRY_PROJECT_SLUG" "${SENTRY_PROJECT_SLUG_VALUE}"
require_env_var "GA4_PROPERTY_ID" "${GA4_PROPERTY_VALUE}"
require_env_var "GCP_BILLING_PROJECT_ID" "${GCP_BILLING_PROJECT_VALUE}"
require_env_var "GCP_BILLING_DATASET" "${GCP_BILLING_DATASET_VALUE}"
require_env_var "GCP_BILLING_TABLE" "${GCP_BILLING_TABLE_VALUE}"
require_env_var "GCP_BILLING_ACCOUNT_ID" "${GCP_BILLING_ACCOUNT_VALUE}"

append_env_var "SENTRY_ORG_SLUG" "${SENTRY_ORG_SLUG_VALUE}"
append_env_var "SENTRY_PROJECT_SLUG" "${SENTRY_PROJECT_SLUG_VALUE}"
append_env_var "GA4_PROPERTY_ID" "${GA4_PROPERTY_VALUE}"
append_env_var "GCP_BILLING_PROJECT_ID" "${GCP_BILLING_PROJECT_VALUE}"
append_env_var "GCP_PROJECT_ID" "${GCP_PROJECT_VALUE}"
append_env_var "GCP_BILLING_DATASET" "${GCP_BILLING_DATASET_VALUE}"
append_env_var "GCP_BILLING_TABLE" "${GCP_BILLING_TABLE_VALUE}"
append_env_var "GCP_BILLING_ACCOUNT_ID" "${GCP_BILLING_ACCOUNT_VALUE}"
append_env_var "OPENROUTER_ANALYTICS_DAYS" "${OPENROUTER_ANALYTICS_DAYS_VALUE}"
append_env_var "OPENROUTER_ANALYTICS_BASE_URL" "${OPENROUTER_ANALYTICS_BASE_VALUE}"
append_env_var "FIXED_COST_CURSOR_BUGBOT_MONTHLY_USD" "${FIXED_COST_CURSOR_BUGBOT_VALUE}"
append_env_var "FIXED_COST_OPENAI_CODEX_MONTHLY_EUR" "${FIXED_COST_OPENAI_CODEX_VALUE}"

SECRETS="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,SUPABASE_URL=SUPABASE_URL:latest,SUPABASE_PUBLISHABLE_KEY=SUPABASE_PUBLISHABLE_KEY:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest,SENTRY_DSN=SENTRY_DSN:latest"
if [ "${ALLOWLIST_SECRET_EXISTS}" = "true" ] && [ -z "${ALLOWLIST_VALUE}" ]; then
  SECRETS="${SECRETS},${ALLOWLIST_SECRET_NAME}=${ALLOWLIST_SECRET_NAME}:latest"
fi

append_secret_if_exists() {
  local secret_name="$1"
  if gcloud secrets describe "${secret_name}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    SECRETS="${SECRETS},${secret_name}=${secret_name}:latest"
  fi
}

append_secret_if_exists "SENTRY_API_TOKEN"
append_secret_if_exists "GA4_ACCESS_TOKEN"
append_secret_if_exists "GCP_BILLING_ACCESS_TOKEN"
append_secret_if_exists "OPENROUTER_PROVISIONING_KEY"

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --allow-unauthenticated \
  --service-account="${ADMIN_ANALYTICS_SA_TO_USE}" \
  --set-env-vars="${ENV_VARS}" \
  --set-secrets="${SECRETS}" \
  --memory 512Mi \
  --cpu 1 \
  --concurrency 50 \
  --min-instances 0 \
  --max-instances 5 \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

echo "✅ Admin analytics deployed"

echo ""
