#!/bin/bash
# Deploy Ingestion API to Cloud Run
# Uses Supabase for database and authentication

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="ingestion-api"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "Building and deploying Ingestion API..."

# Build and push image
docker buildx build --platform linux/amd64 -t ${IMAGE_NAME} -f deploy/Dockerfile.ingestion . --push --provenance=false

echo "🚀 Deploying to Cloud Run..."
echo "   Secrets will be fetched from Secret Manager"

# Deploy to Cloud Run
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,SUPABASE_URL=SUPABASE_URL:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest,OPENROUTER_API_KEY=OPENROUTER_API_KEY:latest,UPLOAD_ALLOWED_EMAILS=UPLOAD_ALLOWED_EMAILS:latest" \
  --set-env-vars="GCS_BUCKET_NAME=localpulse-posters,GCP_PROJECT_ID=localpulse-469114,ENRICHMENT_TOPIC=poster-enrichment,SSCD_THRESHOLD=0.90" \
  --memory 2Gi \
  --cpu 2 \
  --timeout 300 \
  --min-instances 1 \
  --max-instances 10 \
  --cpu-boost \
  --project=${PROJECT_ID}

echo "✅ Ingestion API deployed with Supabase!"
echo "   Database credentials loaded from Secret Manager"

# Cleanup: Remove local images since they're already in GCR
echo "🧹 Cleaning up local Docker images..."
docker image prune -af --filter "label!=keep"
docker builder prune -f
