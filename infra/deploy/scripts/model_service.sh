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
IMAGE_REPO="${MODEL_IMAGE_REPO:-$SERVICE_NAME}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${IMAGE_REPO}:${IMAGE_TAG}"
CACHE_REF="${REGISTRY}/${IMAGE_REPO}:buildcache"
MODEL_BUILD_REGISTRY_CACHE="${MODEL_BUILD_REGISTRY_CACHE:-1}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi
CPU_THROTTLING_FLAG="--cpu-throttling"
if [ "${MODEL_CPU_THROTTLING:-1}" = "0" ]; then
  CPU_THROTTLING_FLAG="--no-cpu-throttling"
fi

echo "Building and deploying Model Service..."
if [ "${MODEL_BUILD_REGISTRY_CACHE}" = "1" ]; then
  echo "   Using CPU-only torch wheels + buildx registry cache"
else
  echo "   Using CPU-only torch wheels (registry cache disabled)"
fi

build_args=(
  --platform linux/amd64
  --label "${DOCKER_DEPLOY_LABEL}"
  -t "${IMAGE_NAME}"
  -f infra/deploy/dockerfiles/Dockerfile.model_service .
  --push
  --provenance=false
)

if [ "${SKIP_BUILD:-0}" != "1" ]; then
  if [ "${MODEL_BUILD_REGISTRY_CACHE}" = "1" ]; then
    build_args+=(
      --cache-from=type=registry,ref="${CACHE_REF}"
      --cache-to=type=registry,ref="${CACHE_REF}",mode=max
    )
  fi

  docker buildx build "${build_args[@]}"
else
  echo "SKIP_BUILD=1; skipping model-service image build."
fi

echo "Deploying to Cloud Run..."

MODEL_SA_TO_USE=$(get_service_account "$MODEL_SA")
ensure_act_as_permission "$MODEL_SA_TO_USE"

MODEL_SECRETS="$(
  printf '%s,%s' \
    "$(secret_ref SUPABASE_DATABASE_URL)" \
    "$(secret_ref SENTRY_DSN)"
)"

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --no-allow-unauthenticated \
  --service-account="${MODEL_SA_TO_USE}" \
  --set-secrets="${MODEL_SECRETS}" \
  --set-env-vars="SSCD_THRESHOLD=${SSCD_THRESHOLD},TOP_N_SIMILAR=${TOP_N_SIMILAR},MODEL_NAME=${MODEL_NAME},EMBEDDING_DIM=${EMBEDDING_DIM},GCP_PROJECT_ID=${PROJECT_ID},ENVIRONMENT=${APP_ENVIRONMENT}" \
  --memory 2Gi \
  --cpu 2 \
  --concurrency "${MODEL_CONCURRENCY}" \
  --timeout 60 \
  --min-instances "${MODEL_MIN_INSTANCES}" \
  --max-instances "${MODEL_MAX_INSTANCES}" \
  --cpu-boost \
  "${CPU_THROTTLING_FLAG}" \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

SERVICE_URL=$(gcloud run services describe ${SERVICE_NAME} --region=${REGION} --project=${PROJECT_ID} --format='value(status.url)')

echo ""
echo "✅ Model Service deployed!"
echo "   URL: ${SERVICE_URL}"
