#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
FRONTEND_DIR="${ROOT_DIR}/apps/frontend"

if [ -z "${SKIP_PREFLIGHT:-}" ]; then
  "${SCRIPT_DIR}/preflight.sh" --frontend
fi
ensure_artifact_cleanup_policy

echo "Building frontend assets..."

if ! command -v bun >/dev/null 2>&1; then
  echo "❌ bun is required to build the frontend. Install bun or run the build manually in ${FRONTEND_DIR}."
  exit 1
fi

pushd "${FRONTEND_DIR}" >/dev/null
bun install --frozen-lockfile
bun run build
popd >/dev/null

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
ensure_act_as_permission "$FRONTEND_SA_TO_USE"

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --allow-unauthenticated \
  --service-account="${FRONTEND_SA_TO_USE}" \
  --set-env-vars="SITE_URL=${SITE_URL},GCP_PROJECT_ID=${PROJECT_ID}" \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,SUPABASE_URL=SUPABASE_URL:latest,SUPABASE_PUBLISHABLE_KEY=SUPABASE_PUBLISHABLE_KEY:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest,SENTRY_DSN=SENTRY_DSN:latest" \
  --memory 512Mi \
  --cpu 1 \
  --concurrency 80 \
  --min-instances 1 \
  --max-instances 10 \
  --project=${PROJECT_ID}

echo "✅ Frontend deployed (min-instances=1)"

echo ""
