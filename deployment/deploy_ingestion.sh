#!/bin/bash
# Deploy Ingestion API to Cloud Run

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="ingestion-api"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "Building and deploying Ingestion API..."

# Build and push image (no cache to ensure code changes are picked up)
docker buildx build --no-cache --platform linux/amd64 -t ${IMAGE_NAME} -f deployment/Dockerfile.ingestion . --push

echo "🚀 Deploying to Cloud Run..."
echo "   Secrets will be fetched from Secret Manager"

# Deploy to Cloud Run
# Use --set-secrets to inject DATABASE_URL from Secret Manager
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-secrets="DATABASE_URL=DATABASE_URL:latest,MOONDREAM_API_KEY=MOONDREAM_API_KEY:latest" \
  --set-env-vars="GCS_BUCKET_NAME=localpulse-posters" \
  --set-env-vars="ENRICHMENT_WORKER_URL=https://enrichment-worker-940133235587.europe-west1.run.app" \
  --set-env-vars="SSCD_THRESHOLD=0.90" \
  --add-cloudsql-instances localpulse-469114:europe-west1:de-onderbuik-db \
  --memory 2Gi \
  --cpu 2 \
  --timeout 300 \
  --max-instances 10 \
  --project=${PROJECT_ID}

echo "✅ Ingestion API deployed!"
echo "   Database credentials loaded from Secret Manager"

# Cleanup: Remove local images since they're already in GCR
echo "🧹 Cleaning up local Docker images..."
docker image prune -af --filter "label!=keep"
docker builder prune -f

