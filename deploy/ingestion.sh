#!/bin/bash
# Deploy Ingestion API to Cloud Run
# Lightweight service - ML processing moved to model_service
#
# PREREQUISITE: Build base image first if not already done:
#   ./deploy/base.sh
#
# This service inherits from gcr.io/localpulse-469114/base:python-3.11

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="ingestion-api"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "Building and deploying Ingestion API..."
echo "   Model Service URL will be loaded from Secret Manager"

# Build and push image
docker buildx build --platform linux/amd64 -t ${IMAGE_NAME} -f deploy/Dockerfile.ingestion . --push --provenance=false

echo "Deploying to Cloud Run..."

# Deploy to Cloud Run
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-secrets="SUPABASE_DATABASE_URL=SUPABASE_DATABASE_URL:latest,SUPABASE_URL=SUPABASE_URL:latest,SUPABASE_SECRET_KEY=SUPABASE_SECRET_KEY:latest,OPENROUTER_API_KEY=OPENROUTER_API_KEY:latest,UPLOAD_ALLOWED_EMAILS=UPLOAD_ALLOWED_EMAILS:latest,MODEL_SERVICE_URL=MODEL_SERVICE_URL:latest" \
  --set-env-vars="SUPABASE_STORAGE_BUCKET=posters,GCP_PROJECT_ID=localpulse-469114,ENRICHMENT_TOPIC=poster-enrichment,SIMILARITY_THRESHOLD=0.90" \
  --memory 512Mi \
  --cpu 1 \
  --timeout 300 \
  --min-instances 0 \
  --max-instances 10 \
  --cpu-boost \
  --project=${PROJECT_ID}

echo "Ingestion API deployed!"
echo "   Memory reduced: 2Gi -> 512Mi (no torch)"
echo "   ML processing via: MODEL_SERVICE_URL (from Secret Manager)"
echo "   Storage: Supabase Storage (bucket: posters)"

# Cleanup local Docker resources to reclaim disk space
echo "🧹 Cleaning up local Docker resources..."
docker image prune -af --filter "label!=keep"
docker builder prune -af  # --all flag removes ALL unused build cache, not just dangling
