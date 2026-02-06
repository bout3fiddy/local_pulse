#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --model-service
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${MODEL_SERVICE}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${SERVICE_NAME}:${IMAGE_TAG}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi

echo "Building and deploying Model Service..."
echo "   Build may take 5-10 minutes due to torch/torchvision"

docker buildx build --platform linux/amd64 \
  --label "${DOCKER_DEPLOY_LABEL}" \
  -t ${IMAGE_NAME} \
  -f infra/deploy/dockerfiles/Dockerfile.model_service . \
  --push --provenance=false

echo "Deploying to Cloud Run..."

MODEL_SA_TO_USE=$(get_service_account "$MODEL_SA")
ensure_act_as_permission "$MODEL_SA_TO_USE"

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --no-allow-unauthenticated \
  --service-account="${MODEL_SA_TO_USE}" \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,SENTRY_DSN=SENTRY_DSN:latest" \
  --set-env-vars="SSCD_THRESHOLD=${SSCD_THRESHOLD},TOP_N_SIMILAR=${TOP_N_SIMILAR},MODEL_NAME=${MODEL_NAME},EMBEDDING_DIM=${EMBEDDING_DIM},GCP_PROJECT_ID=${PROJECT_ID}" \
  --memory 2Gi \
  --cpu 2 \
  --timeout 60 \
  --min-instances 0 \
  --max-instances 5 \
  --cpu-boost \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

SERVICE_URL=$(gcloud run services describe ${SERVICE_NAME} --region=${REGION} --project=${PROJECT_ID} --format='value(status.url)')

echo ""
echo "✅ Model Service deployed!"
echo "   URL: ${SERVICE_URL}"

echo ""
echo "Adding IAM invoker permissions for ingestion..."
INGESTION_SA_TO_USE=$(get_service_account "$INGESTION_SA")
gcloud run services add-iam-policy-binding ${SERVICE_NAME} \
  --member="serviceAccount:${INGESTION_SA_TO_USE}" \
  --role="roles/run.invoker" \
  --region=${REGION} \
  --project=${PROJECT_ID} \
  --quiet || echo "Note: IAM binding may already exist"

echo ""
