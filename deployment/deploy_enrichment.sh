#!/bin/bash
# Deploy Enrichment Worker to Cloud Run

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="enrichment-worker"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "Building and deploying Enrichment Worker..."

# Build and push image
docker build -t ${IMAGE_NAME} -f deployment/Dockerfile.enrichment .
docker push ${IMAGE_NAME}

# Deploy to Cloud Run (as a continuously running service, not a job)
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --no-allow-unauthenticated \
  --set-env-vars="DATABASE_URL=postgresql://postgres:LocalPulse_2025_Secure@/de-onderbuik-db?host=/cloudsql/localpulse-469114:europe-west1:de-onderbuik-db" \
  --set-env-vars="GCS_BUCKET_NAME=localpulse-posters" \
  --set-env-vars="STORAGE_DIR=/app/storage/posters" \
  --set-env-vars="MULTIMODAL_MODEL=google/gemini-2.5-flash-lite-preview-09-2025" \
  --set-env-vars="OPENROUTER_API_KEY=${OPENROUTER_API_KEY}" \
  --set-env-vars="GOOGLE_PLACES_API_KEY=${GOOGLE_PLACES_API_KEY}" \
  --set-env-vars="GOOGLE_CSE_API_KEY=${GOOGLE_CSE_API_KEY}" \
  --set-env-vars="GOOGLE_CSE_ENGINE_ID=${GOOGLE_CSE_ENGINE_ID}" \
  --set-env-vars="SPOTIFY_CLIENT_ID=${SPOTIFY_CLIENT_ID}" \
  --set-env-vars="SPOTIFY_CLIENT_SECRET=${SPOTIFY_CLIENT_SECRET}" \
  --add-cloudsql-instances localpulse-469114:europe-west1:de-onderbuik-db \
  --memory 4Gi \
  --cpu 2 \
  --timeout 3600 \
  --min-instances 1 \
  --max-instances 1

echo "✅ Enrichment Worker deployed!"

