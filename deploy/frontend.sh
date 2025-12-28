#!/bin/bash
# Deploy Dynamic Frontend (FastAPI) to Cloud Run with always-warm instance
# Uses Supabase for database and authentication
#
# PREREQUISITE: Build base image first if not already done:
#   ./deploy/base.sh
#
# This service inherits from gcr.io/localpulse-469114/base:python-3.11

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="frontend"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "🚀 Building and deploying frontend..."

# Build and push image for Cloud Run (linux/amd64)
docker buildx build --platform linux/amd64 \
  -t ${IMAGE_NAME} \
  -f deploy/Dockerfile.frontend . \
  --push --provenance=false

echo "🚀 Deploying to Cloud Run..."

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-env-vars="SITE_URL=https://localpulse.nl" \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,SUPABASE_URL=SUPABASE_URL:latest,SUPABASE_PUBLISHABLE_KEY=SUPABASE_PUBLISHABLE_KEY:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest" \
  --memory 512Mi \
  --cpu 1 \
  --concurrency 80 \
  --min-instances 1 \
  --max-instances 10 \
  --project=${PROJECT_ID}

echo "✅ Frontend deployed with Supabase (min-instances=1)"

# Cleanup local Docker resources to reclaim disk space
echo "🧹 Cleaning up local Docker resources..."
docker image prune -af --filter "label!=keep"
docker builder prune -af  # --all flag removes ALL unused build cache, not just dangling
