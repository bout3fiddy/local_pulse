#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"
trap cleanup_docker EXIT

ensure_artifact_cleanup_policy

IMAGE_NAME="${BASE_IMAGE}"
CACHE_REF="${REGISTRY}/base:buildcache"
BASE_BUILD_REGISTRY_CACHE="${BASE_BUILD_REGISTRY_CACHE:-1}"
BASE_INPUT_HASH="$(bash "${SCRIPT_DIR}/../../scripts/compute_base_input_hash.sh" 2>/dev/null || echo manual)"

echo "=========================================="
echo "Building Shared Base Image"
echo "=========================================="
echo ""
echo "This image contains:"
echo "  - Python 3.14"
echo "  - FastAPI, Uvicorn, AsyncPG"
echo "  - Sentry SDK, Google Cloud Secret Manager"
echo "  - Non-root user (appuser)"
echo ""

# Build and push image
echo "📦 Building base image..."
if [ "${SKIP_BUILD:-0}" != "1" ]; then
  build_args=(
    --platform linux/amd64
    --label "${DOCKER_DEPLOY_LABEL}"
    --label "localpulse.base_inputs=${BASE_INPUT_HASH}"
    -t "${IMAGE_NAME}"
    -t "${REGISTRY}/base:python-3.14-${BASE_INPUT_HASH}"
    -f infra/deploy/dockerfiles/Dockerfile.base .
    --push
    --provenance=false
  )

  if [ "${BASE_BUILD_REGISTRY_CACHE}" = "1" ]; then
    build_args+=(
      --cache-from=type=registry,ref="${CACHE_REF}"
      --cache-to=type=registry,ref="${CACHE_REF}",mode=max
    )
  fi

  docker buildx build "${build_args[@]}"
else
  echo "SKIP_BUILD=1; skipping base image build."
fi

echo ""
echo "✅ Base image pushed: ${IMAGE_NAME}"
echo ""
echo "Services using this base:"
echo "  - frontend (Dockerfile.frontend)"
echo "  - ingestion (Dockerfile.ingestion)"
echo "  - enrichment (Dockerfile.enrichment)"
echo "  - mcp (Dockerfile.mcp)"
echo ""
echo "NOTE: Model Service does NOT use this base (has torch/torchvision)"
echo ""
echo "Run this script when you update shared dependencies."
echo "Then redeploy services to pick up the new base."
