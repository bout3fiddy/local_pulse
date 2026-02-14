#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --frontend
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${FRONTEND_SERVICE}"
IMAGE_REPO="${FRONTEND_IMAGE_REPO:-$SERVICE_NAME}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${IMAGE_REPO}:${IMAGE_TAG}"
CACHE_REF="${REGISTRY}/${IMAGE_REPO}:buildcache"
FRONTEND_BUILD_REGISTRY_CACHE="${FRONTEND_BUILD_REGISTRY_CACHE:-1}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi

echo "Building and deploying frontend..."
if [ "${SKIP_BUILD:-0}" != "1" ]; then
  build_args=(
    --platform linux/amd64
    --label "${DOCKER_DEPLOY_LABEL}"
    -t "${IMAGE_NAME}"
    -f infra/deploy/dockerfiles/Dockerfile.frontend .
    --build-arg BASE_IMAGE="${BASE_IMAGE}"
    --push
    --provenance=false
  )

  if [ "${FRONTEND_BUILD_REGISTRY_CACHE}" = "1" ]; then
    build_args+=(
      --cache-from=type=registry,ref="${CACHE_REF}"
      --cache-to=type=registry,ref="${CACHE_REF}",mode=max
    )
  fi

  docker buildx build "${build_args[@]}"
else
  echo "SKIP_BUILD=1; skipping frontend image build."
fi

echo "Deploying to Cloud Run..."

FRONTEND_SA_TO_USE=$(get_service_account "$FRONTEND_SA")
ensure_act_as_permission "$FRONTEND_SA_TO_USE"

ASTRO_REVALIDATE_URL_VALUE="$(
  gcloud run services describe "${ASTRO_SEO_SERVICE}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --format='value(status.url)' 2>/dev/null || true
)"
FRONTEND_ENV_VARS="SITE_URL=${SITE_URL},GCP_PROJECT_ID=${PROJECT_ID}"
if [ -n "${ASTRO_REVALIDATE_URL_VALUE}" ]; then
  FRONTEND_ENV_VARS="${FRONTEND_ENV_VARS},ASTRO_REVALIDATE_URL=${ASTRO_REVALIDATE_URL_VALUE}/__astro/revalidate"
fi

FRONTEND_SECRETS="$(
  printf '%s,%s,%s,%s,%s' \
    "$(secret_ref SUPABASE_DATABASE_URL)" \
    "$(secret_ref SUPABASE_URL)" \
    "$(secret_ref SUPABASE_PUBLISHABLE_KEY)" \
    "$(secret_ref SUPABASE_SECRET_KEY)" \
    "$(secret_ref SENTRY_DSN)"
)"
if secret_exists "INDEXNOW_KEY"; then
  FRONTEND_SECRETS="${FRONTEND_SECRETS},$(secret_ref INDEXNOW_KEY)"
fi

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --allow-unauthenticated \
  --service-account="${FRONTEND_SA_TO_USE}" \
  --set-env-vars="${FRONTEND_ENV_VARS}" \
  --set-secrets="${FRONTEND_SECRETS}" \
  --memory 512Mi \
  --cpu 1 \
  --concurrency 80 \
  --min-instances 1 \
  --max-instances 10 \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

echo "✅ Frontend deployed (min-instances=1)"

echo ""
