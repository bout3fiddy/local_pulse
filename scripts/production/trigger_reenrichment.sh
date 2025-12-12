#!/bin/bash
# Trigger re-enrichment for all posters in production
#
# Prerequisites:
# 1. Run reset_for_reenrichment.sql in Cloud SQL Console to reset all posters
# 2. This script will then trigger batch processing via the enrichment API
#
# Usage:
#   ./scripts/production/trigger_reenrichment.sh

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="enrichment-worker"
REGION="europe-west1"

ENRICHMENT_URL=$(gcloud run services describe ${SERVICE_NAME} \
  --region=${REGION} \
  --project=${PROJECT_ID} \
  --format='value(status.url)')

echo "=========================================="
echo "Triggering Re-enrichment for All Posters"
echo "=========================================="
echo ""
echo "🔗 Service URL: ${ENRICHMENT_URL}"
echo ""
echo "⚠️  IMPORTANT: Make sure you've run reset_for_reenrichment.sql in Cloud SQL first!"
echo "   This clears all enrichment data and resets posters to pending_pre_enrichment"
echo ""
read -p "Have you run the SQL reset script? (y/n) " -n 1 -r
echo ""
if [[ ! $REPLY =~ ^[Yy]$ ]]
then
    echo "❌ Please run reset_for_reenrichment.sql first:"
    echo "   scripts/db/reset_for_reenrichment.sql"
    echo ""
    echo "   Run it in Cloud SQL Console:"
    echo "   https://console.cloud.google.com/sql/instances/de-onderbuik-db/databases?project=localpulse-469114"
    exit 1
fi

echo ""
echo "🚀 Starting Stage 2: Pre-enrichment..."
echo "   (This will process posters in batches)"
echo ""

# Trigger pre-enrichment (Stage 2) - will process all pending_pre_enrichment posters
PRE_ENRICH_RESPONSE=$(curl -s -X POST "${ENRICHMENT_URL}/pre-enrich" \
  -H "Content-Type: application/json" \
  -d '{}')

echo "Stage 2 Response:"
echo "$PRE_ENRICH_RESPONSE" | python3 -m json.tool || echo "$PRE_ENRICH_RESPONSE"
echo ""

# Wait a bit for Stage 2 to complete
echo "⏳ Waiting 10 seconds for Stage 2 to process..."
sleep 10

echo ""
echo "🚀 Starting Stage 3: Deep enrichment..."
echo "   (This will process posters in batches)"
echo ""

# Trigger deep enrichment (Stage 3) - will process all enriched posters
DEEP_ENRICH_RESPONSE=$(curl -s -X POST "${ENRICHMENT_URL}/deep-enrich" \
  -H "Content-Type: application/json" \
  -d '{}')

echo "Stage 3 Response:"
echo "$DEEP_ENRICH_RESPONSE" | python3 -m json.tool || echo "$DEEP_ENRICH_RESPONSE"
echo ""

echo ""
echo "✅ Re-enrichment triggered!"
echo ""
echo "💡 Note: The enrichment worker processes posters in batches."
echo "   Check status with: ./scripts/production/check_enrichment_status.sh"
echo "   Or view logs: gcloud logs tail --service=${SERVICE_NAME} --region=${REGION} --project=${PROJECT_ID}"
echo ""
