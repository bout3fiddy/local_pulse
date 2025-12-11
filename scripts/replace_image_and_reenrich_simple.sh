#!/bin/bash
# Replace poster image in GCS and trigger re-enrichment via API
# This version doesn't require database access - uses API endpoints

set -e

POSTER_ID="86fc06c2-b9cc-4052-94d3-cc0204cc7482"
LOCAL_IMAGE="images/new_images/patas.pollo_post_26_08_2025_15_49_043707732213867013118.jpg"
PROJECT_ID="localpulse-469114"
GCS_BUCKET="localpulse-posters"
ENRICHMENT_URL="https://enrichment-worker-adwymjh2pa-ew.a.run.app"

echo "=========================================="
echo "Replace Image and Re-enrich Poster"
echo "=========================================="
echo ""
echo "Poster ID: ${POSTER_ID}"
echo "Local image: ${LOCAL_IMAGE}"
echo ""

# Step 1: Get current file_path from database (via Cloud SQL Console query)
echo "📋 Step 1: Get current file_path"
echo ""
echo "Run this query in Cloud SQL Console to get the current file_path:"
echo "   https://console.cloud.google.com/sql/instances/de-onderbuik-db/databases?project=localpulse-469114"
echo ""
echo "SQL:"
echo "SELECT poster_id, file_path FROM posters WHERE poster_id = '${POSTER_ID}';"
echo ""
read -p "Press Enter after you've noted the current file_path..."

# Step 2: Upload new image to GCS
echo ""
echo "📤 Step 2: Uploading new image to GCS..."
FILENAME=$(basename "${LOCAL_IMAGE}")
GCS_KEY="storage/posters/accepted/${FILENAME}"

gsutil cp "${LOCAL_IMAGE}" "gs://${GCS_BUCKET}/${GCS_KEY}"
GCS_URI="gs://${GCS_BUCKET}/${GCS_KEY}"

echo "   ✅ Uploaded: ${GCS_URI}"
echo ""

# Step 3: Update database file_path
echo "💾 Step 3: Update database file_path"
echo ""
echo "Run this SQL in Cloud SQL Console:"
echo ""
cat << EOF
-- Update file_path and reset status for re-enrichment
UPDATE posters
SET file_path = '${GCS_URI}',
    status = 'pending_pre_enrichment',
    vision_status = 'pending_vision',
    vision_completed_at = NULL,
    enriched_at = NULL
WHERE poster_id = '${POSTER_ID}';

-- Clear existing enrichment data
DELETE FROM vision_analysis WHERE poster_id = '${POSTER_ID}';
DELETE FROM entities WHERE poster_id = '${POSTER_ID}';
DELETE FROM events WHERE poster_id = '${POSTER_ID}';
EOF
echo ""
read -p "Press Enter after you've run the SQL..."

# Step 4: Trigger Stage 2: Pre-enrichment
echo ""
echo "🚀 Step 4: Triggering Stage 2 (pre-enrichment)..."
RESPONSE=$(curl -s -X POST "${ENRICHMENT_URL}/pre-enrich" \
  -H "Content-Type: application/json" \
  -d "{\"poster_id\": \"${POSTER_ID}\"}")

echo "$RESPONSE" | python3 -m json.tool

if echo "$RESPONSE" | grep -q '"status": "success"'; then
    echo "   ✅ Pre-enrichment completed"
else
    echo "   ❌ Pre-enrichment failed"
    exit 1
fi

# Step 5: Trigger Stage 3: Deep enrichment
echo ""
echo "🚀 Step 5: Triggering Stage 3 (deep-enrichment)..."
RESPONSE=$(curl -s -X POST "${ENRICHMENT_URL}/deep-enrich" \
  -H "Content-Type: application/json" \
  -d "{\"poster_id\": \"${POSTER_ID}\"}")

echo "$RESPONSE" | python3 -m json.tool

if echo "$RESPONSE" | grep -q '"status": "success"'; then
    echo "   ✅ Deep-enrichment completed"
else
    echo "   ❌ Deep-enrichment failed"
    exit 1
fi

echo ""
echo "✅ Complete! Poster ${POSTER_ID} has been re-enriched."
echo "   View at: https://www.localpulse.nl/#${POSTER_ID}"
