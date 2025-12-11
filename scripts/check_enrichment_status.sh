#!/bin/bash
# Check enrichment status in production

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="enrichment-worker"
REGION="europe-west1"

ENRICHMENT_URL=$(gcloud run services describe ${SERVICE_NAME} \
  --region=${REGION} \
  --project=${PROJECT_ID} \
  --format='value(status.url)')

echo "=========================================="
echo "Enrichment Status Check"
echo "=========================================="
echo ""
echo "🔗 Service URL: ${ENRICHMENT_URL}"
echo ""

# Check pre-enrichment status
echo "📊 Stage 2: Pre-enrichment status..."
PRE_ENRICH_RESPONSE=$(curl -s -X POST "${ENRICHMENT_URL}/pre-enrich")
echo "$PRE_ENRICH_RESPONSE" | python3 -m json.tool
echo ""

# Check deep enrichment status
echo "📊 Stage 3: Deep enrichment status..."
DEEP_ENRICH_RESPONSE=$(curl -s -X POST "${ENRICHMENT_URL}/deep-enrich")
echo "$DEEP_ENRICH_RESPONSE" | python3 -m json.tool
echo ""

echo "💡 If processed=0, posters may need to be imported first."
echo "   Check: local_posters_for_production.sql"
