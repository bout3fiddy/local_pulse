#!/bin/bash
# Deploy Pub/Sub Bridge Service for Static Site Generator

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="pubsub-bridge"
REGION="europe-west1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"
TOPIC_NAME="site-rebuild"
SUBSCRIPTION_NAME="${SERVICE_NAME}-subscription"

echo "🌉 Building and deploying Pub/Sub Bridge Service..."

# Build and push image (explicitly for linux/amd64 platform for Cloud Run)
docker buildx build --platform linux/amd64 -t ${IMAGE_NAME} -f deployment/Dockerfile.pubsub_bridge . --push

echo "🚀 Deploying Cloud Run Service..."

# Deploy Cloud Run Service
SERVICE_URL=$(gcloud run deploy ${SERVICE_NAME} \
  --image ${IMAGE_NAME} \
  --platform managed \
  --region ${REGION} \
  --allow-unauthenticated \
  --set-env-vars="PROJECT_ID=${PROJECT_ID}" \
  --set-env-vars="REGION=${REGION}" \
  --set-env-vars="JOB_NAME=static-site-generator" \
  --memory 256Mi \
  --cpu 0.5 \
  --timeout 60 \
  --min-instances 0 \
  --max-instances 5 \
  --project=${PROJECT_ID} \
  --format="value(status.url)")

echo "✅ Service deployed at: ${SERVICE_URL}"

echo "🔗 Creating Pub/Sub push subscription..."

# Create Pub/Sub topic if it doesn't exist
gcloud pubsub topics describe ${TOPIC_NAME} --project=${PROJECT_ID} 2>/dev/null || \
    gcloud pubsub topics create ${TOPIC_NAME} --project=${PROJECT_ID}

# Delete existing subscription if it exists
gcloud pubsub subscriptions delete ${SUBSCRIPTION_NAME} --project=${PROJECT_ID} 2>/dev/null || true

# Create push subscription pointing to Cloud Run Service
# Use Cloud Run's default service account for authentication
CLOUD_RUN_SA="${PROJECT_ID}@${PROJECT_ID}.iam.gserviceaccount.com"
gcloud pubsub subscriptions create ${SUBSCRIPTION_NAME} \
  --topic=${TOPIC_NAME} \
  --push-endpoint="${SERVICE_URL}/pubsub-push" \
  --push-auth-service-account="${CLOUD_RUN_SA}" \
  --project=${PROJECT_ID} || \
  echo "⚠️  Subscription creation failed. You may need to create it manually or grant permissions."

echo "✅ Pub/Sub Bridge Service deployed!"
echo "   Service: ${SERVICE_NAME}"
echo "   URL: ${SERVICE_URL}"
echo "   Topic: ${TOPIC_NAME}"
echo "   Subscription: ${SUBSCRIPTION_NAME}"

# Cleanup: Remove local images since they're already in GCR
echo "🧹 Cleaning up local Docker images..."
docker image prune -af --filter "label!=keep"
docker builder prune -f

