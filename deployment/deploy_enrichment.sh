#!/bin/bash
# Deploy Enrichment Worker to Cloud Run

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="enrichment-worker"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "Building and deploying Enrichment Worker..."

# Build and push image (explicitly for linux/amd64 platform for Cloud Run)
docker buildx build --platform linux/amd64 -t ${IMAGE_NAME} -f deployment/Dockerfile.enrichment . --push

echo "🚀 Deploying to Cloud Run..."
echo "   Secrets will be fetched directly from Secret Manager by the application"

# Deploy to Cloud Run (as a continuously running service, not a job)
# No secrets in deployment - application fetches them from Secret Manager
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --no-allow-unauthenticated \
  --set-env-vars="GCS_BUCKET_NAME=localpulse-posters,STORAGE_DIR=/app/storage/posters" \
  --set-secrets=BATCH_SIZE=BATCH_SIZE:latest \
  --add-cloudsql-instances localpulse-469114:europe-west1:de-onderbuik-db \
  --memory 4Gi \
  --cpu 2 \
  --timeout 3600 \
  --min-instances 1 \
  --max-instances 1 \
  --project=${PROJECT_ID}

echo "✅ Enrichment Worker deployed!"
echo "   Application will fetch secrets from Secret Manager on startup"

# Cleanup: Remove local images since they're already in GCR
echo "🧹 Cleaning up local Docker images..."
docker image prune -af --filter "label!=keep"
docker builder prune -f

