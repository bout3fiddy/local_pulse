#!/bin/bash
# Setup permissions for site-rebuild Pub/Sub pipeline

set -e

PROJECT_ID="localpulse-469114"
PROJECT_NUMBER="940133235587"
TOPIC_NAME="site-rebuild"
SUBSCRIPTION_NAME="pubsub-bridge-subscription"
SERVICE_NAME="pubsub-bridge"
REGION="europe-west1"

echo "🔐 Setting up site-rebuild Pub/Sub permissions..."

# 1. Grant Pub/Sub service agent permission to invoke pubsub-bridge
PUBSUB_SA="service-${PROJECT_NUMBER}@gcp-sa-pubsub.iam.gserviceaccount.com"

gcloud run services add-iam-policy-binding ${SERVICE_NAME} \
  --member="serviceAccount:${PUBSUB_SA}" \
  --role="roles/run.invoker" \
  --region=${REGION} \
  --project=${PROJECT_ID}

# 2. Grant enrichment service permission to publish to site-rebuild topic
gcloud pubsub topics add-iam-policy-binding ${TOPIC_NAME} \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role="roles/pubsub.publisher" \
  --project=${PROJECT_ID}

# 3. Verify subscription configuration
gcloud pubsub subscriptions describe ${SUBSCRIPTION_NAME} --project=${PROJECT_ID}

echo "✅ Permissions configured successfully"


