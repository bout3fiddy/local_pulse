#!/bin/bash
# Setup Cloud Pub/Sub for poster enrichment pipeline

set -e

PROJECT_ID="localpulse-469114"
TOPIC_NAME="poster-enrichment"
SUBSCRIPTION_NAME="poster-enrichment-worker"
ENRICHMENT_URL="https://enrichment-worker-940133235587.europe-west1.run.app/pubsub-push"

echo "🚀 Setting up Cloud Pub/Sub for enrichment pipeline..."
echo ""

# 1. Create topic
echo "📢 Creating Pub/Sub topic: $TOPIC_NAME"
gcloud pubsub topics create $TOPIC_NAME \
  --project=$PROJECT_ID \
  --message-retention-duration=7d \
  || echo "   Topic already exists (OK)"

echo ""

# 2. Create push subscription
echo "📬 Creating push subscription to enrichment worker"
gcloud pubsub subscriptions create $SUBSCRIPTION_NAME \
  --topic=$TOPIC_NAME \
  --push-endpoint=$ENRICHMENT_URL \
  --ack-deadline=600 \
  --message-retention-duration=7d \
  --min-retry-delay=10s \
  --max-retry-delay=600s \
  --project=$PROJECT_ID \
  || echo "   Subscription already exists (OK)"

echo ""

# 3. Grant Pub/Sub service account permission to invoke Cloud Run
echo "🔐 Granting Pub/Sub permissions to invoke enrichment worker..."
PUBSUB_SA="service-940133235587@gcp-sa-pubsub.iam.gserviceaccount.com"

gcloud run services add-iam-policy-binding enrichment-worker \
  --member="serviceAccount:${PUBSUB_SA}" \
  --role="roles/run.invoker" \
  --region=europe-west1 \
  --project=$PROJECT_ID

echo ""
echo "✅ Pub/Sub setup complete!"
echo ""
echo "📊 Summary:"
echo "   Topic: $TOPIC_NAME"
echo "   Subscription: $SUBSCRIPTION_NAME"
echo "   Endpoint: $ENRICHMENT_URL"
echo ""
echo "💡 Usage:"
echo "   - New posters auto-trigger via Pub/Sub"
echo "   - Re-enrich: python scripts/pipeline/reenrich_posters.py"
echo ""

