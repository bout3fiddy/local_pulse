#!/bin/bash
# Deploy Feed In Service (Telegram Implementation) to Cloud Run

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="feed-in"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "📥 Building and deploying Feed In Service (Telegram implementation)..."

# Build and push image (explicitly for linux/amd64 platform for Cloud Run)
echo "📦 Building Docker image for linux/amd64..."
docker buildx build --platform linux/amd64 -t ${IMAGE_NAME} -f deployment/Dockerfile.feed_in . --push

echo "🚀 Deploying to Cloud Run..."
echo "   Service: ${SERVICE_NAME}"
echo "   Region: ${REGION}"
echo "   Secrets will be fetched from Secret Manager"

# Deploy to Cloud Run
gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-secrets="TELEGRAM_BOT_TOKEN=TELEGRAM_BOT_TOKEN:latest" \
  --set-env-vars="INGESTION_API_URL=https://ingestion-api-940133235587.europe-west1.run.app" \
  --set-env-vars="LOG_LEVEL=INFO" \
  --memory 512Mi \
  --cpu 1 \
  --timeout 60 \
  --min-instances 0 \
  --max-instances 10 \
  --project=${PROJECT_ID}

echo "✅ Feed In Service deployed!"
echo ""
echo "📝 Next steps:"
echo "   1. The Telegram webhook URL will be automatically set on service startup"
echo "   2. Test by sending an image to your Telegram bot"
echo ""
echo "🔍 Service URL:"
gcloud run services describe ${SERVICE_NAME} --region ${REGION} --format 'value(status.url)'
echo ""
echo "📊 View logs:"
echo "   gcloud logs tail --service=${SERVICE_NAME} --region=${REGION}"

# Cleanup: Remove local images since they're already in GCR
echo ""
echo "🧹 Cleaning up local Docker images..."
docker image prune -af --filter "label!=keep"
docker builder prune -f

