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

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --allow-unauthenticated \
  --service-account="${INGESTION_SA_TO_USE}" \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,SUPABASE_URL=SUPABASE_URL:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest,OPENROUTER_API_KEY=OPENROUTER_API_KEY:latest,MODEL_SERVICE_URL=MODEL_SERVICE_URL:latest,SENTRY_DSN=SENTRY_DSN:latest" \
  --set-env-vars="SUPABASE_STORAGE_BUCKET=${SUPABASE_STORAGE_BUCKET},GCP_PROJECT_ID=${PROJECT_ID},ENRICHMENT_TOPIC=poster-enrichment,SSCD_THRESHOLD=${SSCD_THRESHOLD}" \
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
