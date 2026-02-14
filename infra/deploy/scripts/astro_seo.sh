#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --astro-seo
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${ASTRO_SEO_SERVICE}"
IMAGE_REPO="${ASTRO_SEO_IMAGE_REPO:-$SERVICE_NAME}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${IMAGE_REPO}:${IMAGE_TAG}"
CACHE_REF="${REGISTRY}/${IMAGE_REPO}:buildcache"
ASTRO_BUILD_REGISTRY_CACHE="${ASTRO_BUILD_REGISTRY_CACHE:-1}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi

resolve_frontend_api_url() {
  if [ -n "${FRONTEND_API_URL_OVERRIDE:-}" ]; then
    echo "${FRONTEND_API_URL_OVERRIDE}"
    return 0
  fi

  gcloud run services describe "${FRONTEND_SERVICE}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --format='value(status.url)' 2>/dev/null || true
}

FRONTEND_API_URL_VALUE="$(resolve_frontend_api_url)"
if [ -z "${FRONTEND_API_URL_VALUE}" ]; then
  echo "❌ Unable to resolve FRONTEND_API_URL for Astro SEO deploy."
  echo "   Set FRONTEND_API_URL_OVERRIDE explicitly and retry."
  exit 1
fi

echo "Building and deploying Astro SEO..."
if [ "${SKIP_BUILD:-0}" != "1" ]; then
  build_args=(
    --platform linux/amd64
    --label "${DOCKER_DEPLOY_LABEL}"
    -t "${IMAGE_NAME}"
    -f infra/deploy/dockerfiles/Dockerfile.astro_seo .
    --push
    --provenance=false
  )

  if [ "${ASTRO_BUILD_REGISTRY_CACHE}" = "1" ]; then
    build_args+=(
      --cache-from=type=registry,ref="${CACHE_REF}"
      --cache-to=type=registry,ref="${CACHE_REF}",mode=max
    )
  fi

  docker buildx build "${build_args[@]}"
else
  echo "SKIP_BUILD=1; skipping astro-seo image build."
fi

echo "Deploying Astro SEO to Cloud Run..."

ASTRO_SEO_SA_TO_USE=$(get_service_account "$ASTRO_SEO_SA")
ensure_act_as_permission "$ASTRO_SEO_SA_TO_USE"

ENV_VARS="SITE_URL=${SITE_URL},FRONTEND_API_URL=${FRONTEND_API_URL_VALUE}"
if [ -n "${ASTRO_REVALIDATE_TOKEN:-}" ]; then
  ENV_VARS="${ENV_VARS},ASTRO_REVALIDATE_TOKEN=${ASTRO_REVALIDATE_TOKEN}"
fi

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --allow-unauthenticated \
  --service-account="${ASTRO_SEO_SA_TO_USE}" \
  --set-env-vars="${ENV_VARS}" \
  --memory 512Mi \
  --cpu 1 \
  --concurrency 80 \
  --min-instances 0 \
  --max-instances 20 \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

echo "✅ Astro SEO deployed"
echo ""
