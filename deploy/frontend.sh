#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --frontend
fi

SERVICE_NAME="${FRONTEND_SERVICE}"
IMAGE_NAME="${REGISTRY}/${SERVICE_NAME}:latest"

echo "Building and deploying frontend..."

docker buildx build --platform linux/amd64 \
  -t ${IMAGE_NAME} \
  -f deploy/Dockerfile.frontend . \
  --build-arg BASE_IMAGE="${BASE_IMAGE}" \
  --push --provenance=false

echo "Deploying to Cloud Run..."

FRONTEND_SA_TO_USE=$(get_service_account "$FRONTEND_SA")

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --allow-unauthenticated \
  --service-account="${FRONTEND_SA_TO_USE}" \
  --set-env-vars="SITE_URL=${SITE_URL}" \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,SUPABASE_URL=SUPABASE_URL:latest,SUPABASE_PUBLISHABLE_KEY=SUPABASE_PUBLISHABLE_KEY:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest" \
  --memory 512Mi \
  --cpu 1 \
  --concurrency 80 \
  --min-instances 1 \
  --max-instances 10 \
  --project=${PROJECT_ID}

echo "✅ Frontend deployed (min-instances=1)"

echo ""
echo "🧹 Cleaning up local Docker resources..."
docker image prune -af --filter "label!=keep"
docker builder prune -af
