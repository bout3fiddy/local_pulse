#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --mcp-service
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${MCP_SERVICE}"
IMAGE_REPO="${MCP_IMAGE_REPO:-$SERVICE_NAME}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${IMAGE_REPO}:${IMAGE_TAG}"
CACHE_REF="${REGISTRY}/${IMAGE_REPO}:buildcache"
MCP_BUILD_REGISTRY_CACHE="${MCP_BUILD_REGISTRY_CACHE:-1}"
MODEL_SERVICE_URL_OVERRIDE="${MODEL_SERVICE_URL_OVERRIDE:-}"
MODEL_SERVICE_URL_TRANSITION=""
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi
CPU_THROTTLING_FLAG="--cpu-throttling"
if [ "${MCP_CPU_THROTTLING:-1}" = "0" ]; then
  CPU_THROTTLING_FLAG="--no-cpu-throttling"
fi
CPU_BOOST_FLAG="--cpu-boost"
if [ "${MCP_CPU_BOOST:-1}" = "0" ]; then
  CPU_BOOST_FLAG="--no-cpu-boost"
fi

echo "Building and deploying MCP Service..."
if [ "${SKIP_BUILD:-0}" != "1" ]; then
  build_args=(
    --platform linux/amd64
    --label "${DOCKER_DEPLOY_LABEL}"
    -t "${IMAGE_NAME}"
    -f infra/deploy/dockerfiles/Dockerfile.mcp .
    --build-arg BASE_IMAGE="${BASE_IMAGE}"
    --push
    --provenance=false
  )

  if [ "${MCP_BUILD_REGISTRY_CACHE}" = "1" ]; then
    build_args+=(
      --cache-from=type=registry,ref="${CACHE_REF}"
      --cache-to=type=registry,ref="${CACHE_REF}",mode=max
    )
  fi

  docker buildx build "${build_args[@]}"
else
  echo "SKIP_BUILD=1; skipping mcp image build."
fi

echo "Deploying to Cloud Run..."

MCP_SA_TO_USE=$(get_service_account "$MCP_SA")
ensure_act_as_permission "$MCP_SA_TO_USE"

MCP_ENV_VARS="SITE_URL=${SITE_URL},GCP_PROJECT_ID=${PROJECT_ID},ENVIRONMENT=${APP_ENVIRONMENT},SUPABASE_STORAGE_BUCKET=${SUPABASE_STORAGE_BUCKET},GCS_BUCKET_NAME=${GCS_BUCKET_NAME},STORAGE_DIR=${STORAGE_DIR}"

if [ -n "${MODEL_SERVICE_URL_OVERRIDE}" ]; then
  echo "Using explicit MODEL_SERVICE_URL override for MCP deploy."
  MCP_SECRETS="$(
    printf '%s,%s,%s,%s' \
      "$(secret_ref SUPABASE_DATABASE_URL)" \
      "$(secret_ref SUPABASE_URL)" \
      "$(secret_ref SUPABASE_SECRET_KEY)" \
      "$(secret_ref SENTRY_DSN)"
  )"
  MODEL_SERVICE_URL_TRANSITION="secret_to_env"
  MCP_ENV_VARS="${MCP_ENV_VARS},MODEL_SERVICE_URL=${MODEL_SERVICE_URL_OVERRIDE}"
else
  MCP_SECRETS="$(
    printf '%s,%s,%s,%s,%s' \
      "$(secret_ref SUPABASE_DATABASE_URL)" \
      "$(secret_ref SUPABASE_URL)" \
      "$(secret_ref SUPABASE_SECRET_KEY)" \
      "$(secret_ref MODEL_SERVICE_URL)" \
      "$(secret_ref SENTRY_DSN)"
  )"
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
  --region ${REGION} \
  --allow-unauthenticated \
  --service-account="${MCP_SA_TO_USE}" \
  --set-env-vars="${MCP_ENV_VARS}" \
  --set-secrets="${MCP_SECRETS}" \
  --memory 512Mi \
  --cpu 1 \
  --concurrency "${MCP_CONCURRENCY}" \
  --timeout 300 \
  --min-instances "${MCP_MIN_INSTANCES}" \
  --max-instances "${MCP_MAX_INSTANCES}" \
  "${CPU_BOOST_FLAG}" \
  "${CPU_THROTTLING_FLAG}" \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

SERVICE_URL=$(gcloud run services describe ${SERVICE_NAME} --region=${REGION} --project=${PROJECT_ID} --format='value(status.url)')

echo ""
echo "✅ MCP Service deployed!"
echo "   URL: ${SERVICE_URL}"
echo ""
