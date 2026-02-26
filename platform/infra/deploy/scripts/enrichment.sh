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
IMAGE_REPO="${ENRICHMENT_IMAGE_REPO:-$SERVICE_NAME}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
IMAGE_NAME="${REGISTRY}/${IMAGE_REPO}:${IMAGE_TAG}"
CACHE_REF="${REGISTRY}/${IMAGE_REPO}:buildcache"
ENRICHMENT_BUILD_REGISTRY_CACHE="${ENRICHMENT_BUILD_REGISTRY_CACHE:-1}"
DEPLOY_TRAFFIC_FLAGS=()
if [ "${CLOUD_RUN_NO_TRAFFIC:-0}" = "1" ]; then
  DEPLOY_TRAFFIC_FLAGS+=(--no-traffic)
fi
CPU_THROTTLING_FLAG="--cpu-throttling"
if [ "${ENRICHMENT_CPU_THROTTLING:-1}" = "0" ]; then
  CPU_THROTTLING_FLAG="--no-cpu-throttling"
fi
CPU_BOOST_FLAG="--no-cpu-boost"

echo "Building and deploying Enrichment Worker..."

if [ "${SKIP_BUILD:-0}" != "1" ]; then
  build_args=(
    --platform linux/amd64
    --label "${DOCKER_DEPLOY_LABEL}"
    -t "${IMAGE_NAME}"
    -f platform/infra/deploy/dockerfiles/Dockerfile.enrichment .
    --build-arg BASE_IMAGE="${BASE_IMAGE}"
    --push
    --provenance=false
  )

  if [ "${ENRICHMENT_BUILD_REGISTRY_CACHE}" = "1" ]; then
    build_args+=(
      --cache-from=type=registry,ref="${CACHE_REF}"
      --cache-to=type=registry,ref="${CACHE_REF}",mode=max
    )
  fi

  docker buildx build "${build_args[@]}"
else
  echo "SKIP_BUILD=1; skipping enrichment image build."
fi

echo "Deploying to Cloud Run (authenticated - internal service only)..."

ENRICHMENT_SA_TO_USE=$(get_service_account "$ENRICHMENT_SA")
ensure_act_as_permission "$ENRICHMENT_SA_TO_USE"

CURRENT_SERVICE_JSON="$(gcloud run services describe "${SERVICE_NAME}" --region="${REGION}" --project="${PROJECT_ID}" --format json 2>/dev/null || true)"
current_env_value() {
  local key="$1"
  if [ -z "${CURRENT_SERVICE_JSON}" ]; then
    return 0
  fi
  if ! command -v jq >/dev/null 2>&1; then
    return 0
  fi
  jq -r --arg k "$key" '[
    (.spec.template.spec.containers[0].env // .template.containers[0].env // [])[]?
    | select(.name == $k)
    | .value
  ] | first // ""' <<<"${CURRENT_SERVICE_JSON}"
}

VISION_SECRET_NAME="MULTIMODAL_MODEL"
if ! secret_exists "${VISION_SECRET_NAME}"; then
  if secret_exists "VISION_MODEL"; then
    VISION_SECRET_NAME="VISION_MODEL"
  fi
fi

ENRICHMENT_SECRETS="$(
  printf '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s' \
    "$(secret_ref SUPABASE_DATABASE_URL)" \
    "$(secret_ref BATCH_SIZE)" \
    "$(secret_ref OPENROUTER_API_KEY)" \
    "$(secret_ref GOOGLE_PLACES_API_KEY)" \
    "$(secret_ref SPOTIFY_CLIENT_ID)" \
    "$(secret_ref SPOTIFY_CLIENT_SECRET)" \
    "$(secret_ref SOUNDCLOUD_CLIENT_ID)" \
    "$(secret_ref SOUNDCLOUD_CLIENT_SECRET)" \
    "$(secret_ref TEXT_MODEL)" \
    "$(secret_ref SCRAPER_MODEL)" \
    "$(secret_ref "${VISION_SECRET_NAME}")"
)"
ENRICHMENT_SECRETS="${ENRICHMENT_SECRETS},$(secret_ref SENTRY_DSN)"

effective_pubsub_audience="${PUBSUB_AUDIENCE:-}"
if [ -z "${effective_pubsub_audience}" ]; then
  effective_pubsub_audience="$(current_env_value PUBSUB_AUDIENCE)"
fi
effective_pubsub_sa="${PUBSUB_PUSH_SA_EMAIL:-}"
if [ -z "${effective_pubsub_sa}" ]; then
  effective_pubsub_sa="$(current_env_value PUBSUB_SERVICE_ACCOUNT_EMAIL)"
fi

ENRICHMENT_ENV_VARS="GCS_BUCKET_NAME=${GCS_BUCKET_NAME},STORAGE_DIR=${STORAGE_DIR},GCP_PROJECT_ID=${PROJECT_ID},ENVIRONMENT=${APP_ENVIRONMENT}"
if [ -n "${effective_pubsub_sa}" ]; then
  ENRICHMENT_ENV_VARS="${ENRICHMENT_ENV_VARS},PUBSUB_SERVICE_ACCOUNT_EMAIL=${effective_pubsub_sa}"
fi
if [ -n "${effective_pubsub_audience}" ]; then
  ENRICHMENT_ENV_VARS="${ENRICHMENT_ENV_VARS},PUBSUB_AUDIENCE=${effective_pubsub_audience}"
fi

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --no-allow-unauthenticated \
  --service-account="${ENRICHMENT_SA_TO_USE}" \
  --set-env-vars="${ENRICHMENT_ENV_VARS}" \
  --set-secrets="${ENRICHMENT_SECRETS}" \
  --memory 4Gi \
  --cpu 2 \
  --concurrency "${ENRICHMENT_CONCURRENCY}" \
  --timeout 3600 \
  --min-instances "${ENRICHMENT_MIN_INSTANCES}" \
  --max-instances "${ENRICHMENT_MAX_INSTANCES}" \
  "${CPU_BOOST_FLAG}" \
  "${CPU_THROTTLING_FLAG}" \
  "${DEPLOY_TRAFFIC_FLAGS[@]}" \
  --project=${PROJECT_ID}

if [ -n "${effective_pubsub_audience}" ]; then
  gcloud run services update "${SERVICE_NAME}" \
    --region "${REGION}" \
    --project "${PROJECT_ID}" \
    --update-annotations "run.googleapis.com/custom-audiences=[\"${effective_pubsub_audience}\"]" \
    >/dev/null
fi

echo ""
echo "✅ Enrichment Worker deployed (authenticated)"

ENRICHMENT_URL=$(gcloud run services describe ${SERVICE_NAME} --region=${REGION} --project=${PROJECT_ID} --format='value(status.url)')
echo "   URL: ${ENRICHMENT_URL}"
echo ""
