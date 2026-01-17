#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --admin-analytics
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${ADMIN_ANALYTICS_SERVICE}"
IMAGE_NAME="${REGISTRY}/${SERVICE_NAME}:latest"

echo "Building and deploying admin analytics..."

docker buildx build --platform linux/amd64 \
  -t ${IMAGE_NAME} \
  -f deploy/Dockerfile.admin_analytics . \
  --build-arg BASE_IMAGE="${BASE_IMAGE}" \
  --push --provenance=false

echo "Deploying to Cloud Run..."

ADMIN_ANALYTICS_SA_TO_USE=$(get_service_account "$ADMIN_ANALYTICS_SA")
ensure_act_as_permission "$ADMIN_ANALYTICS_SA_TO_USE"

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --allow-unauthenticated \
  --service-account="${ADMIN_ANALYTICS_SA_TO_USE}" \
  --set-env-vars="ADMIN_ANALYTICS_DIST_DIR=apps/admin_platform/dist,ANALYTICS_PARQUET_BUCKET=${ANALYTICS_PARQUET_BUCKET:-},ANALYTICS_PARQUET_PREFIX=${ANALYTICS_PARQUET_PREFIX:-analytics},ANALYTICS_PARQUET_LOCAL_DIR=${ANALYTICS_PARQUET_LOCAL_DIR:-/tmp/localpulse-analytics},ANALYTICS_USE_PARQUET=${ANALYTICS_USE_PARQUET:-false},ANALYTICS_TIMEZONE=${ANALYTICS_TIMEZONE:-Europe/Amsterdam},ANALYTICS_ADMIN_ALLOWLIST=${ANALYTICS_ADMIN_ALLOWLIST:-fiddyresearch@gmail.com}" \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,SUPABASE_URL=SUPABASE_URL:latest,SUPABASE_PUBLISHABLE_KEY=SUPABASE_PUBLISHABLE_KEY:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest,SENTRY_DSN=SENTRY_DSN:latest" \
  --memory 512Mi \
  --cpu 1 \
  --concurrency 50 \
  --min-instances 0 \
  --max-instances 5 \
  --project=${PROJECT_ID}

echo "✅ Admin analytics deployed"

echo ""
