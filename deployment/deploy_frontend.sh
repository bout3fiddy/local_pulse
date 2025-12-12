#!/bin/bash
# Deploy Dynamic Frontend (FastAPI) to Cloud Run with always-warm instance

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="frontend"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "🚀 Building and deploying frontend..."

# Build and push image for Cloud Run (linux/amd64)
docker buildx build --platform linux/amd64 \
  -t ${IMAGE_NAME} \
  -f deployment/Dockerfile.frontend . \
  --push

echo "🚀 Deploying to Cloud Run..."

gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-env-vars="GCS_BUCKET_NAME=localpulse-posters,SITE_URL=https://localpulse.nl,USE_CLOUD_SQL_PROXY=false" \
  --set-secrets="DATABASE_URL=DATABASE_URL:latest" \
  --set-cloudsql-instances localpulse-469114:europe-west1:de-onderbuik-db \
  --memory 512Mi \
  --cpu 1 \
  --concurrency 80 \
  --min-instances 1 \
  --max-instances 10 \
  --project=${PROJECT_ID}

echo "✅ Frontend deployed with min-instances=1"

# Cleanup local images
docker image prune -af --filter "label!=keep"
docker builder prune -f

