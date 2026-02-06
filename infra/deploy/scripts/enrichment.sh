#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --enrichment
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${ENRICHMENT_SERVICE}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${SERVICE_NAME}:${IMAGE_TAG}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi

echo "Building and deploying Enrichment Worker..."

docker buildx build --platform linux/amd64 \
  --label "${DOCKER_DEPLOY_LABEL}" \
  -t ${IMAGE_NAME} \
  -f infra/deploy/dockerfiles/Dockerfile.enrichment . \
  --build-arg BASE_IMAGE="${BASE_IMAGE}" \
  --push --provenance=false

echo "Deploying to Cloud Run (authenticated - internal service only)..."

ENRICHMENT_SA_TO_USE=$(get_service_account "$ENRICHMENT_SA")
ensure_act_as_permission "$ENRICHMENT_SA_TO_USE"

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --no-allow-unauthenticated \
  --service-account="${ENRICHMENT_SA_TO_USE}" \
  --set-env-vars="GCS_BUCKET_NAME=${GCS_BUCKET_NAME},STORAGE_DIR=${STORAGE_DIR},GCP_PROJECT_ID=${PROJECT_ID}" \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,BATCH_SIZE=BATCH_SIZE:latest,OPENROUTER_API_KEY=OPENROUTER_API_KEY:latest,GOOGLE_PLACES_API_KEY=GOOGLE_PLACES_API_KEY:latest,SENTRY_DSN=SENTRY_DSN:latest" \
  --memory 4Gi \
  --cpu 2 \
  --timeout 3600 \
  --min-instances 0 \
  --max-instances 1 \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

echo ""
echo "✅ Enrichment Worker deployed (authenticated)"

ENRICHMENT_URL=$(gcloud run services describe ${SERVICE_NAME} --region=${REGION} --project=${PROJECT_ID} --format='value(status.url)')
echo "   URL: ${ENRICHMENT_URL}"

echo ""
echo "Adding IAM binding for ingestion service to invoke enrichment..."
INGESTION_SA_TO_USE=$(get_service_account "$INGESTION_SA")
gcloud run services add-iam-policy-binding ${SERVICE_NAME} \
  --member="serviceAccount:${INGESTION_SA_TO_USE}" \
  --role="roles/run.invoker" \
  --region=${REGION} \
  --project=${PROJECT_ID} \
  --quiet || echo "Note: IAM binding may already exist"

echo ""

if [ -z "${SKIP_PUBSUB_SETUP:-}" ]; then
  echo "Configuring Pub/Sub push subscription and auth..."
  "${SCRIPT_DIR}/setup-pubsub.sh"
else
  echo "Skipping Pub/Sub setup (SKIP_PUBSUB_SETUP is set)"
fi

echo ""
