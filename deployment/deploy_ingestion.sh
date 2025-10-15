#!/bin/bash
# Deploy Ingestion API to Cloud Run

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="ingestion-api"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "Building and deploying Ingestion API..."

# Build and push image
docker build -t ${IMAGE_NAME} -f deployment/Dockerfile.ingestion .
docker push ${IMAGE_NAME}

# Deploy to Cloud Run
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-env-vars="DATABASE_URL=postgresql://postgres:LocalPulse_2025_Secure@/de-onderbuik-db?host=/cloudsql/localpulse-469114:europe-west1:de-onderbuik-db" \
  --set-env-vars="GCS_BUCKET_NAME=localpulse-posters" \
  --set-env-vars="MOONDREAM_API_KEY=${MOONDREAM_API_KEY}" \
  --add-cloudsql-instances localpulse-469114:europe-west1:de-onderbuik-db \
  --memory 2Gi \
  --cpu 2 \
  --timeout 300 \
  --max-instances 10

echo "✅ Ingestion API deployed!"

