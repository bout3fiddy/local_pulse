#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --frontend
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${FRONTEND_SERVICE}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${SERVICE_NAME}:${IMAGE_TAG}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi

echo "Building and deploying frontend..."

docker buildx build --platform linux/amd64 \
  --label "${DOCKER_DEPLOY_LABEL}" \
  -t ${IMAGE_NAME} \
  -f infra/deploy/dockerfiles/Dockerfile.frontend . \
  --build-arg BASE_IMAGE="${BASE_IMAGE}" \
  --push --provenance=false

echo "Deploying to Cloud Run..."

FRONTEND_SA_TO_USE=$(get_service_account "$FRONTEND_SA")
ensure_act_as_permission "$FRONTEND_SA_TO_USE"

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --allow-unauthenticated \
  --service-account="${FRONTEND_SA_TO_USE}" \
  --set-env-vars="SITE_URL=${SITE_URL},GCP_PROJECT_ID=${PROJECT_ID}" \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,SUPABASE_URL=SUPABASE_URL:latest,SUPABASE_PUBLISHABLE_KEY=SUPABASE_PUBLISHABLE_KEY:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest,SENTRY_DSN=SENTRY_DSN:latest" \
  --memory 512Mi \
  --cpu 1 \
  --concurrency 80 \
  --min-instances 1 \
  --max-instances 10 \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

echo "✅ Frontend deployed (min-instances=1)"

echo ""
