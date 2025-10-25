#!/bin/bash
# Complete Pub/Sub Permissions Setup
# Ensures ALL components can properly interact with Pub/Sub

set -e

PROJECT_ID="localpulse-469114"
PROJECT_NUMBER="940133235587"
TOPIC_NAME="poster-enrichment"
SUBSCRIPTION_NAME="poster-enrichment-worker"

echo "🔐 Setting up complete Pub/Sub permissions..."
echo ""

# 1. Grant Ingestion Service (Cloud Run) permission to PUBLISH
echo "📤 Granting ingestion-api permission to publish..."
gcloud pubsub topics add-iam-policy-binding $TOPIC_NAME \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role="roles/pubsub.publisher" \
  --project=$PROJECT_ID

echo ""

# 2. Grant Enrichment Service permission to RECEIVE (already done, but verify)
echo "📥 Verifying enrichment-worker can receive push subscriptions..."
gcloud run services add-iam-policy-binding enrichment-worker \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-pubsub.iam.gserviceaccount.com" \
  --role="roles/run.invoker" \
  --region=europe-west1 \
  --project=$PROJECT_ID

echo ""

# 3. Grant YOUR user account permission to publish (for manual re-enrichment)
echo "👤 Granting your account permission to publish..."
USER_EMAIL=$(gcloud config get-value account 2>/dev/null)
gcloud pubsub topics add-iam-policy-binding $TOPIC_NAME \
  --member="user:${USER_EMAIL}" \
  --role="roles/pubsub.publisher" \
  --project=$PROJECT_ID

echo ""

# 4. Grant service account permission to subscribe (for local testing)
echo "🔍 Granting service account subscription permissions..."
gcloud pubsub subscriptions add-iam-policy-binding $SUBSCRIPTION_NAME \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role="roles/pubsub.subscriber" \
  --project=$PROJECT_ID

echo ""

# 5. Verify all permissions
echo "✅ Verifying permissions..."
echo ""
echo "📋 Topic IAM Policy:"
gcloud pubsub topics get-iam-policy $TOPIC_NAME --project=$PROJECT_ID --format="table(bindings.role,bindings.members)"

echo ""
echo "📋 Subscription IAM Policy:"
gcloud pubsub subscriptions get-iam-policy $SUBSCRIPTION_NAME --project=$PROJECT_ID --format="table(bindings.role,bindings.members)"

echo ""
echo "✅ All permissions configured!"
echo ""
echo "🧪 Test publishing:"
echo "   gcloud pubsub topics publish $TOPIC_NAME --message='test' --attribute=poster_id=test-123"
echo ""
echo "🔄 Re-enrich posters:"
echo "   poetry run python scripts/pipeline/reenrich_posters.py --all --limit 5"
echo ""

