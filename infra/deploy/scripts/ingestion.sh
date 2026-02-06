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
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${SERVICE_NAME}:${IMAGE_TAG}"
MODEL_SERVICE_URL_OVERRIDE="${MODEL_SERVICE_URL_OVERRIDE:-}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi

echo "Building and deploying Ingestion API..."

docker buildx build --platform linux/amd64 \
  --label "${DOCKER_DEPLOY_LABEL}" \
  -t ${IMAGE_NAME} \
  -f infra/deploy/dockerfiles/Dockerfile.ingestion . \
  --build-arg BASE_IMAGE="${BASE_IMAGE}" \
  --push --provenance=false

echo "Deploying to Cloud Run..."

INGESTION_SA_TO_USE=$(get_service_account "$INGESTION_SA")
ensure_act_as_permission "$INGESTION_SA_TO_USE"

INGESTION_ENV_VARS="SUPABASE_STORAGE_BUCKET=${SUPABASE_STORAGE_BUCKET},GCP_PROJECT_ID=${PROJECT_ID},ENRICHMENT_TOPIC=${ENRICHMENT_TOPIC},SSCD_THRESHOLD=${SSCD_THRESHOLD}"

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
  --timeout 300 \
  --min-instances 0 \
  --max-instances 10 \
  --cpu-boost \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

echo "✅ Ingestion API deployed!"
echo "   Auth: Public endpoint with per-user upload limits"

echo ""
