#!/bin/bash
# Deploy Enrichment Worker to Cloud Run
#
# PREREQUISITE: Build base image first if not already done:
#   ./deploy/base.sh
#
# This service inherits from gcr.io/localpulse-469114/base:python-3.11

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="enrichment-worker"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "=========================================="
echo "Building and deploying Enrichment Worker"
echo "=========================================="
echo ""

# Build and push image (explicitly for linux/amd64 platform for Cloud Run)
echo "📦 Step 1: Building Docker image..."
echo "   Platform: linux/amd64"
echo "   Image: ${IMAGE_NAME}"
docker buildx build --platform linux/amd64 -t ${IMAGE_NAME} -f deploy/Dockerfile.enrichment . --push --provenance=false

echo ""
echo "🚀 Step 2: Deploying to Cloud Run..."
echo "   Service: ${SERVICE_NAME}"
echo "   Region: ${REGION}"
echo "   Secrets will be fetched directly from Secret Manager by the application"
echo ""

# Deploy to Cloud Run (as a continuously running service, not a job)
# No secrets in deployment - application fetches them from Secret Manager
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-env-vars="GCS_BUCKET_NAME=localpulse-posters,STORAGE_DIR=/app/storage/posters" \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,BATCH_SIZE=BATCH_SIZE:latest,OPENROUTER_API_KEY=OPENROUTER_API_KEY:latest,GOOGLE_PLACES_API_KEY=GOOGLE_PLACES_API_KEY:latest" \
  --memory 4Gi \
  --cpu 2 \
  --timeout 3600 \
  --min-instances 0 \
  --max-instances 1 \
  --project=${PROJECT_ID}

echo ""
echo "✅ Enrichment Worker deployed with Supabase!"
echo ""
echo "📋 Service Details:"
ENRICHMENT_URL=$(gcloud run services describe ${SERVICE_NAME} --region=${REGION} --project=${PROJECT_ID} --format='value(status.url)')
echo "   URL: ${ENRICHMENT_URL}"
echo ""
echo "🔍 View logs:"
echo "   gcloud logs tail --service=${SERVICE_NAME} --region=${REGION} --project=${PROJECT_ID}"
echo ""
echo "📊 Trigger re-enrichment:"
echo "   ./scripts/trigger_reenrichment.sh"
echo ""

# Cleanup local Docker resources to reclaim disk space
echo "🧹 Cleaning up local Docker resources..."
docker image prune -af --filter "label!=keep"
docker builder prune -af  # --all flag removes ALL unused build cache, not just dangling

