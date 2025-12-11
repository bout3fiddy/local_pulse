#!/bin/bash
# Replace poster image in GCS and trigger re-enrichment via API
# Fully automated version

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

# Step 1: Upload new image to GCS (use same filename structure)
echo "📤 Step 1: Uploading new image to GCS..."
FILENAME=$(basename "${LOCAL_IMAGE}")
# Use the same GCS key structure - we'll replace the existing file
# First, try to get current file_path, or use standard structure
GCS_KEY="storage/posters/accepted/${FILENAME}"

gsutil cp "${LOCAL_IMAGE}" "gs://${GCS_BUCKET}/${GCS_KEY}"
GCS_URI="gs://${GCS_BUCKET}/${GCS_KEY}"

echo "   ✅ Uploaded: ${GCS_URI}"
echo ""

# Step 2: Provide SQL to update database
echo "💾 Step 2: Run this SQL in Cloud SQL Console:"
echo "   https://console.cloud.google.com/sql/instances/de-onderbuik-db/databases?project=localpulse-469114"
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
echo "⏳ Waiting 5 seconds for you to run the SQL..."
sleep 5

# Step 3: Trigger Stage 2: Pre-enrichment
echo ""
echo "🚀 Step 3: Triggering Stage 2 (pre-enrichment)..."
RESPONSE=$(curl -s -X POST "${ENRICHMENT_URL}/pre-enrich" \
  -H "Content-Type: application/json" \
  -d "{\"poster_id\": \"${POSTER_ID}\"}")

echo "$RESPONSE" | python3 -m json.tool

if echo "$RESPONSE" | python3 -c "import sys, json; data=json.load(sys.stdin); sys.exit(0 if data.get('status') == 'success' else 1)" 2>/dev/null; then
    echo "   ✅ Pre-enrichment completed"
else
    echo "   ❌ Pre-enrichment failed"
    exit 1
fi

# Step 4: Trigger Stage 3: Deep enrichment
echo ""
echo "🚀 Step 4: Triggering Stage 3 (deep-enrichment)..."
RESPONSE=$(curl -s -X POST "${ENRICHMENT_URL}/deep-enrich" \
  -H "Content-Type: application/json" \
  -d "{\"poster_id\": \"${POSTER_ID}\"}")

echo "$RESPONSE" | python3 -m json.tool

if echo "$RESPONSE" | python3 -c "import sys, json; data=json.load(sys.stdin); sys.exit(0 if data.get('status') == 'success' else 1)" 2>/dev/null; then
    echo "   ✅ Deep-enrichment completed"
else
    echo "   ❌ Deep-enrichment failed"
    exit 1
fi

echo ""
echo "✅ Complete! Poster ${POSTER_ID} has been re-enriched."
echo "   View at: https://www.localpulse.nl/#${POSTER_ID}"
