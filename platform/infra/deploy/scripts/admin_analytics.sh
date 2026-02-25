#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

if [ -n "${ADMIN_ANALYTICS_ENV_FILE:-}" ]; then
  if [ ! -f "${ADMIN_ANALYTICS_ENV_FILE}" ]; then
    echo "ERROR: ADMIN_ANALYTICS_ENV_FILE does not exist: ${ADMIN_ANALYTICS_ENV_FILE}"
    exit 1
  fi
  set -a
  # shellcheck disable=SC1090
  source "${ADMIN_ANALYTICS_ENV_FILE}"
  set +a
fi

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --admin-analytics
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${ADMIN_ANALYTICS_SERVICE}"
IMAGE_REPO="${ADMIN_ANALYTICS_IMAGE_REPO:-$SERVICE_NAME}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${IMAGE_REPO}:${IMAGE_TAG}"
CACHE_REF="${REGISTRY}/${IMAGE_REPO}:buildcache"
ADMIN_ANALYTICS_BUILD_REGISTRY_CACHE="${ADMIN_ANALYTICS_BUILD_REGISTRY_CACHE:-1}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi
CPU_THROTTLING_FLAG="--cpu-throttling"
if [ "${ADMIN_CPU_THROTTLING:-1}" = "0" ]; then
  CPU_THROTTLING_FLAG="--no-cpu-throttling"
fi
CPU_BOOST_FLAG="--no-cpu-boost"

CURRENT_SERVICE_JSON="$(gcloud run services describe "${SERVICE_NAME}" --region="${REGION}" --project="${PROJECT_ID}" --format json 2>/dev/null || true)"
current_env_value() {
  local key="$1"
  if [ -z "${CURRENT_SERVICE_JSON}" ]; then
    return 0
  fi
  if ! command -v jq >/dev/null 2>&1; then
    return 0
  fi
  jq -r --arg k "$key" '[
    (.spec.template.spec.containers[0].env // .template.containers[0].env // [])[]?
    | select(.name == $k)
    | .value
  ] | first // ""' <<<"${CURRENT_SERVICE_JSON}"
}

resolve_first_non_empty() {
  local value=""
  for value in "$@"; do
    if [ -n "${value}" ]; then
      echo "${value}"
      return 0
    fi
  done
  echo ""
  return 0
}

ALLOWLIST_VALUE="${ANALYTICS_ADMIN_ALLOWLIST:-${ADMIN_ANALYTICS_ALLOWLIST:-}}"
ALLOWLIST_ENV_NAME="ANALYTICS_ADMIN_ALLOWLIST"
if [ -z "${ANALYTICS_ADMIN_ALLOWLIST:-}" ] && [ -n "${ADMIN_ANALYTICS_ALLOWLIST:-}" ]; then
  ALLOWLIST_ENV_NAME="ADMIN_ANALYTICS_ALLOWLIST"
fi
if [ -z "${ALLOWLIST_VALUE}" ]; then
  ALLOWLIST_VALUE="$(resolve_first_non_empty "$(current_env_value ANALYTICS_ADMIN_ALLOWLIST)" "$(current_env_value ADMIN_ANALYTICS_ALLOWLIST)")"
  if [ -n "$(current_env_value ADMIN_ANALYTICS_ALLOWLIST)" ] && [ -z "$(current_env_value ANALYTICS_ADMIN_ALLOWLIST)" ]; then
    ALLOWLIST_ENV_NAME="ADMIN_ANALYTICS_ALLOWLIST"
  fi
fi
ALLOWLIST_SECRET_NAME="ANALYTICS_ADMIN_ALLOWLIST"
ALLOWLIST_SECRET_EXISTS=false
if secret_exists "${ALLOWLIST_SECRET_NAME}"; then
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

if [ "${SKIP_BUILD:-0}" != "1" ]; then
  build_args=(
    --platform linux/amd64
    --label "${DOCKER_DEPLOY_LABEL}"
    -t "${IMAGE_NAME}"
    -f platform/infra/deploy/dockerfiles/Dockerfile.admin_analytics .
    --build-arg BASE_IMAGE="${BASE_IMAGE}"
    --push
    --provenance=false
  )

  if [ "${ADMIN_ANALYTICS_BUILD_REGISTRY_CACHE}" = "1" ]; then
    build_args+=(
      --cache-from=type=registry,ref="${CACHE_REF}"
      --cache-to=type=registry,ref="${CACHE_REF}",mode=max
    )
  fi

  docker buildx build "${build_args[@]}"
else
  echo "SKIP_BUILD=1; skipping admin-analytics image build."
fi

echo "Deploying to Cloud Run..."

ADMIN_ANALYTICS_SA_TO_USE=$(get_service_account "$ADMIN_ANALYTICS_SA")
ensure_act_as_permission "$ADMIN_ANALYTICS_SA_TO_USE"

ENV_VARS="ADMIN_ANALYTICS_DIST_DIR=services/admin-platform/dist,ANALYTICS_TIMEZONE=${ANALYTICS_TIMEZONE:-Europe/Amsterdam}"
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

SENTRY_ORG_SLUG_VALUE="$(resolve_first_non_empty "${SENTRY_ORG_SLUG:-}" "${SENTRY_ORG:-}" "$(current_env_value SENTRY_ORG_SLUG)")"
SENTRY_PROJECT_SLUG_VALUE="$(resolve_first_non_empty "${SENTRY_PROJECT_SLUG:-}" "${SENTRY_PROJECT:-}" "$(current_env_value SENTRY_PROJECT_SLUG)")"
GA4_PROPERTY_VALUE="$(resolve_first_non_empty "${GA4_PROPERTY_ID:-}" "${GA4_PROPERTY:-}" "$(current_env_value GA4_PROPERTY_ID)")"
GCP_BILLING_PROJECT_VALUE="$(resolve_first_non_empty "${GCP_BILLING_PROJECT_ID:-}" "${BQ_BILLING_PROJECT_ID:-}" "$(current_env_value GCP_BILLING_PROJECT_ID)")"
GCP_PROJECT_VALUE="$(resolve_first_non_empty "${GCP_PROJECT_ID:-}" "${GCP_PROJECT:-}" "${GCLOUD_PROJECT:-}" "${GOOGLE_CLOUD_PROJECT:-}" "$(current_env_value GCP_PROJECT_ID)" "${PROJECT_ID}")"
GCP_BILLING_DATASET_VALUE="$(resolve_first_non_empty "${GCP_BILLING_DATASET:-}" "${BQ_BILLING_DATASET:-}" "$(current_env_value GCP_BILLING_DATASET)")"
GCP_BILLING_TABLE_VALUE="$(resolve_first_non_empty "${GCP_BILLING_TABLE:-}" "${BQ_BILLING_TABLE:-}" "$(current_env_value GCP_BILLING_TABLE)")"
GCP_BILLING_ACCOUNT_VALUE="$(resolve_first_non_empty "${GCP_BILLING_ACCOUNT_ID:-}" "${BILLING_ACCOUNT_ID:-}" "$(current_env_value GCP_BILLING_ACCOUNT_ID)")"
OPENROUTER_ANALYTICS_DAYS_VALUE="$(resolve_first_non_empty "${OPENROUTER_ANALYTICS_DAYS:-}" "${OPENROUTER_ACTIVITY_DAYS:-}" "$(current_env_value OPENROUTER_ANALYTICS_DAYS)")"
OPENROUTER_ANALYTICS_BASE_VALUE="$(resolve_first_non_empty "${OPENROUTER_ANALYTICS_BASE_URL:-}" "${OPENROUTER_ACTIVITY_URL:-}" "$(current_env_value OPENROUTER_ANALYTICS_BASE_URL)")"
FIXED_COST_CURSOR_BUGBOT_VALUE="$(resolve_first_non_empty "${FIXED_COST_CURSOR_BUGBOT_MONTHLY_USD:-}" "$(current_env_value FIXED_COST_CURSOR_BUGBOT_MONTHLY_USD)" "60")"
FIXED_COST_OPENAI_CODEX_VALUE="$(resolve_first_non_empty "${FIXED_COST_OPENAI_CODEX_MONTHLY_EUR:-}" "$(current_env_value FIXED_COST_OPENAI_CODEX_MONTHLY_EUR)" "229")"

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
append_env_var "ENVIRONMENT" "${APP_ENVIRONMENT}"

SECRETS="$(
  printf '%s,%s,%s,%s,%s' \
    "$(secret_ref SUPABASE_DATABASE_URL)" \
    "$(secret_ref SUPABASE_URL)" \
    "$(secret_ref SUPABASE_PUBLISHABLE_KEY)" \
    "$(secret_ref SUPABASE_SECRET_KEY)" \
    "$(secret_ref SENTRY_DSN)"
)"
if [ "${ALLOWLIST_SECRET_EXISTS}" = "true" ] && [ -z "${ALLOWLIST_VALUE}" ]; then
  SECRETS="${SECRETS},$(secret_ref "${ALLOWLIST_SECRET_NAME}")"
fi

append_secret_if_exists() {
  local secret_name="$1"
  if secret_exists "${secret_name}"; then
    SECRETS="${SECRETS},$(secret_ref "${secret_name}")"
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
  --concurrency "${ADMIN_CONCURRENCY}" \
  --min-instances "${ADMIN_MIN_INSTANCES}" \
  --max-instances "${ADMIN_MAX_INSTANCES}" \
  "${CPU_BOOST_FLAG}" \
  "${CPU_THROTTLING_FLAG}" \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

echo "✅ Admin analytics deployed"

echo ""
