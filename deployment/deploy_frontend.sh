#!/bin/bash
# Deploy Frontend Web App to Cloud Run

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="frontend-web"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "🎨 Building and deploying Frontend Web App..."

# Build and push image (explicitly for linux/amd64 platform for Cloud Run)
docker buildx build --platform linux/amd64 -t ${IMAGE_NAME} -f deployment/Dockerfile.frontend . --push

echo "🚀 Deploying to Cloud Run..."
echo "   Secrets will be fetched from Secret Manager"
echo "   Frontend will be publicly accessible"

# Deploy to Cloud Run
# Frontend is public-facing and should auto-scale
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-secrets="DATABASE_URL=DATABASE_URL:latest" \
  --set-env-vars="GCS_BUCKET_NAME=localpulse-posters" \
  --set-env-vars="USE_CLOUD_SQL_PROXY=false" \
  --add-cloudsql-instances localpulse-469114:europe-west1:de-onderbuik-db \
  --memory 1Gi \
  --cpu 1 \
  --timeout 60 \
  --min-instances 0 \
  --max-instances 10 \
  --project=${PROJECT_ID}

echo "✅ Frontend Web App deployed!"
echo "   URL will be shown above ☝️"
echo "   Point your domain DNS to this URL!"

# Cleanup: Remove local images since they're already in GCR
echo "🧹 Cleaning up local Docker images..."
docker image prune -af --filter "label!=keep"
docker builder prune -f


