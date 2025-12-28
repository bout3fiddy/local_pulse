#!/bin/bash
# Build and push shared base image for Local Pulse services
# Run this when shared dependencies change (fastapi, asyncpg, etc.)
# Services (frontend, ingestion, enrichment) inherit from this base

set -e

PROJECT_ID="localpulse-469114"
IMAGE_NAME="gcr.io/${PROJECT_ID}/base:python-3.11"

echo "=========================================="
echo "Building Shared Base Image"
echo "=========================================="
echo ""
echo "This image contains:"
echo "  - Python 3.11"
echo "  - FastAPI, Uvicorn, AsyncPG"
echo "  - Sentry SDK, Google Cloud Secret Manager"
echo "  - Non-root user (appuser)"
echo ""

# Build and push image
echo "📦 Building base image..."
docker buildx build --platform linux/amd64 \
  -t ${IMAGE_NAME} \
  -f deploy/Dockerfile.base . \
  --push --provenance=false

echo ""
echo "✅ Base image pushed: ${IMAGE_NAME}"
echo ""
echo "Services using this base:"
echo "  - frontend (Dockerfile.frontend)"
echo "  - ingestion (Dockerfile.ingestion)"
echo "  - enrichment (Dockerfile.enrichment)"
echo ""
echo "NOTE: Model Service does NOT use this base (has torch/torchvision)"
echo ""
echo "Run this script when you update shared dependencies."
echo "Then redeploy services to pick up the new base."
