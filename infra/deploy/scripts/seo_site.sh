#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --seo-site
fi
ensure_artifact_cleanup_policy

SERVICE_NAME="${SEO_SITE_SERVICE}"
IMAGE_REPO="${SEO_SITE_IMAGE_REPO:-$SERVICE_NAME}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${IMAGE_REPO}:${IMAGE_TAG}"
CACHE_REF="${REGISTRY}/${IMAGE_REPO}:buildcache"
SEO_SITE_BUILD_REGISTRY_CACHE="${SEO_SITE_BUILD_REGISTRY_CACHE:-1}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi

echo "Building and deploying seo-site..."
if [ "${SKIP_BUILD:-0}" != "1" ]; then
  build_args=(
    --platform linux/amd64
    --label "${DOCKER_DEPLOY_LABEL}"
    -t "${IMAGE_NAME}"
    -f infra/deploy/dockerfiles/Dockerfile.seo_site .
    --push
    --provenance=false
  )

  if [ "${SEO_SITE_BUILD_REGISTRY_CACHE}" = "1" ]; then
    build_args+=(
      --cache-from=type=registry,ref="${CACHE_REF}"
      --cache-to=type=registry,ref="${CACHE_REF}",mode=max
    )
  fi

  docker buildx build "${build_args[@]}"
else
  echo "SKIP_BUILD=1; skipping seo-site image build."
fi

echo "Deploying seo-site to Cloud Run..."

SEO_SITE_SA_TO_USE=$(get_service_account "$SEO_SITE_SA")
ensure_act_as_permission "$SEO_SITE_SA_TO_USE"

FRONTEND_INTERNAL_URL="${FRONTEND_INTERNAL_URL_OVERRIDE:-}"
if [ -z "${FRONTEND_INTERNAL_URL}" ]; then
  FRONTEND_INTERNAL_URL="$(
    gcloud run services describe "${FRONTEND_SERVICE}" \
      --region "${REGION}" \
      --project "${PROJECT_ID}" \
      --format='value(status.url)' 2>/dev/null || true
  )"
fi
if [ -z "${FRONTEND_INTERNAL_URL}" ]; then
  echo "⚠️  Could not resolve frontend internal URL; falling back to SITE_URL for SEO API fetch."
  FRONTEND_INTERNAL_URL="${SITE_URL}"
fi

SEO_SITE_SECRETS=""
if secret_exists "SEO_REVALIDATE_TOKEN"; then
  SEO_SITE_SECRETS="$(secret_ref SEO_REVALIDATE_TOKEN)"
fi

deploy_args=(
  run deploy "${SERVICE_NAME}"
  --image "${IMAGE_NAME}"
  --region "${REGION}"
  --allow-unauthenticated
  --service-account="${SEO_SITE_SA_TO_USE}"
  --set-env-vars="SITE_URL=${SITE_URL},FRONTEND_INTERNAL_URL=${FRONTEND_INTERNAL_URL},FRONTEND_API_URL=${FRONTEND_INTERNAL_URL},SEO_EVENT_CACHE_TTL_SECONDS=${SEO_EVENT_CACHE_TTL_SECONDS:-0}"
  --memory 512Mi
  --cpu 1
  --concurrency 80
  --timeout 300
  --min-instances 0
  --max-instances 20
  --project="${PROJECT_ID}"
)

if [ -n "${SEO_SITE_SECRETS}" ]; then
  deploy_args+=(--set-secrets="${SEO_SITE_SECRETS}")
fi
deploy_args+=("${DEPLOY_TRAFFIC_FLAGS[@]}")

gcloud "${deploy_args[@]}"

echo "✅ seo-site deployed"
