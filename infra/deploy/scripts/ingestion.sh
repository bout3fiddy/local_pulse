#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --ingestion
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${INGESTION_SERVICE}"
IMAGE_REPO="${INGESTION_IMAGE_REPO:-$SERVICE_NAME}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${IMAGE_REPO}:${IMAGE_TAG}"
CACHE_REF="${REGISTRY}/${IMAGE_REPO}:buildcache"
INGESTION_BUILD_REGISTRY_CACHE="${INGESTION_BUILD_REGISTRY_CACHE:-1}"
MODEL_SERVICE_URL_OVERRIDE="${MODEL_SERVICE_URL_OVERRIDE:-}"
DEPLOY_TRAFFIC_FLAGS=()
MODEL_SERVICE_URL_TRANSITION=""
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi
CPU_THROTTLING_FLAG="--cpu-throttling"
if [ "${INGESTION_CPU_THROTTLING:-1}" = "0" ]; then
  CPU_THROTTLING_FLAG="--no-cpu-throttling"
fi

echo "Building and deploying Ingestion API..."

if [ "${SKIP_BUILD:-0}" != "1" ]; then
  build_args=(
    --platform linux/amd64
    --label "${DOCKER_DEPLOY_LABEL}"
    -t "${IMAGE_NAME}"
    -f infra/deploy/dockerfiles/Dockerfile.ingestion .
    --build-arg BASE_IMAGE="${BASE_IMAGE}"
    --push
    --provenance=false
  )

  if [ "${INGESTION_BUILD_REGISTRY_CACHE}" = "1" ]; then
    build_args+=(
      --cache-from=type=registry,ref="${CACHE_REF}"
      --cache-to=type=registry,ref="${CACHE_REF}",mode=max
    )
  fi

  docker buildx build "${build_args[@]}"
else
  echo "SKIP_BUILD=1; skipping ingestion image build."
fi

echo "Deploying to Cloud Run..."

INGESTION_SA_TO_USE=$(get_service_account "$INGESTION_SA")
ensure_act_as_permission "$INGESTION_SA_TO_USE"

INGESTION_ENV_VARS="SUPABASE_STORAGE_BUCKET=${SUPABASE_STORAGE_BUCKET},GCP_PROJECT_ID=${PROJECT_ID},ENRICHMENT_TOPIC=${ENRICHMENT_TOPIC},SSCD_THRESHOLD=${SSCD_THRESHOLD},ENVIRONMENT=${APP_ENVIRONMENT}"

if [ -n "${MODEL_SERVICE_URL_OVERRIDE}" ]; then
  echo "Using explicit MODEL_SERVICE_URL override for ingestion deploy."
  INGESTION_SECRETS="$(
    printf '%s,%s,%s,%s,%s' \
      "$(secret_ref SUPABASE_DATABASE_URL)" \
      "$(secret_ref SUPABASE_URL)" \
      "$(secret_ref SUPABASE_SECRET_KEY)" \
      "$(secret_ref OPENROUTER_API_KEY)" \
      "$(secret_ref SENTRY_DSN)"
  )"
  # Transition MODEL_SERVICE_URL from secret-backed to literal before deploy.
  MODEL_SERVICE_URL_TRANSITION="secret_to_env"
  INGESTION_ENV_VARS="${INGESTION_ENV_VARS},MODEL_SERVICE_URL=${MODEL_SERVICE_URL_OVERRIDE}"
else
  INGESTION_SECRETS="$(
    printf '%s,%s,%s,%s,%s,%s' \
      "$(secret_ref SUPABASE_DATABASE_URL)" \
      "$(secret_ref SUPABASE_URL)" \
      "$(secret_ref SUPABASE_SECRET_KEY)" \
      "$(secret_ref OPENROUTER_API_KEY)" \
      "$(secret_ref MODEL_SERVICE_URL)" \
      "$(secret_ref SENTRY_DSN)"
  )"
  # Transition MODEL_SERVICE_URL from literal to secret-backed before deploy.
  MODEL_SERVICE_URL_TRANSITION="env_to_secret"
fi

if [ "${MODEL_SERVICE_URL_TRANSITION}" = "secret_to_env" ]; then
  gcloud run services update "${SERVICE_NAME}" \
    --region "${REGION}" \
    --project "${PROJECT_ID}" \
    --image "${IMAGE_NAME}" \
    --remove-secrets MODEL_SERVICE_URL >/dev/null
elif [ "${MODEL_SERVICE_URL_TRANSITION}" = "env_to_secret" ]; then
  gcloud run services update "${SERVICE_NAME}" \
    --region "${REGION}" \
    --project "${PROJECT_ID}" \
    --image "${IMAGE_NAME}" \
    --remove-env-vars MODEL_SERVICE_URL >/dev/null
fi

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --allow-unauthenticated \
  --service-account="${INGESTION_SA_TO_USE}" \
  --set-secrets="${INGESTION_SECRETS}" \
  --set-env-vars="${INGESTION_ENV_VARS}" \
  --memory 512Mi \
  --cpu 1 \
  --concurrency "${INGESTION_CONCURRENCY}" \
  --timeout 300 \
  --min-instances "${INGESTION_MIN_INSTANCES}" \
  --max-instances "${INGESTION_MAX_INSTANCES}" \
  --cpu-boost \
  "${CPU_THROTTLING_FLAG}" \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

echo "✅ Ingestion API deployed!"
echo "   Auth: Public endpoint with per-user upload limits"

echo ""
