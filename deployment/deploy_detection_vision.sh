#!/bin/bash
# Deploy Combined Detection & Vision Worker to Cloud Run
# Replaces separate deploy_ingestion.sh and deploy_vision.sh

set -e

PROJECT_ID="localpulse-469114"
REGION="europe-west1"
SERVICE_NAME="detection-vision-worker"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}"

echo "🚀 Deploying Combined Detection & Vision Worker..."
echo "   Project: ${PROJECT_ID}"
echo "   Region: ${REGION}"
echo "   Service: ${SERVICE_NAME}"
echo ""

# Build Docker image
echo "📦 Building Docker image..."
docker build -f deployment/Dockerfile.detection_vision -t ${IMAGE_NAME}:latest .

# Push to Google Container Registry
echo "⬆️  Pushing image to GCR..."
docker push ${IMAGE_NAME}:latest

# Deploy to Cloud Run
echo "🚀 Deploying to Cloud Run..."
gcloud run deploy ${SERVICE_NAME} \
    --image ${IMAGE_NAME}:latest \
    --platform managed \
    --region ${REGION} \
    --project ${PROJECT_ID} \
    --memory 2Gi \
    --cpu 2 \
    --timeout 900s \
    --max-instances 10 \
    --allow-unauthenticated \
    --set-env-vars "PYTHONUNBUFFERED=1" \
    --set-secrets "DATABASE_URL=DATABASE_URL:latest,OPENROUTER_API_KEY=OPENROUTER_API_KEY:latest,MOONDREAM_API_KEY=MOONDREAM_API_KEY:latest,GCS_BUCKET_NAME=GCS_BUCKET_NAME:latest"

echo ""
echo "✅ Deployment complete!"
echo ""
echo "Service URL:"
gcloud run services describe ${SERVICE_NAME} \
    --platform managed \
    --region ${REGION} \
    --project ${PROJECT_ID} \
    --format 'value(status.url)'

