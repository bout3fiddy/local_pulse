#!/bin/bash
# Complete Reset: Database + GCS + Re-upload Original Images
#
# Purpose:
#    Start completely fresh with original images (not cropped ones).
#    Prevents the 3% padding accumulation problem.

set -e

cd /Users/swadhinnanda/Projects/git/local_pulse

PROJECT_ID="localpulse-469114"
BUCKET="gs://localpulse-posters"

echo "⚠️  COMPLETE RESET - This will:"
echo "   1. Clear Cloud SQL database"
echo "   2. Delete ALL posters from GCS bucket"
echo "   3. Upload original images from images/ folder"
echo ""
read -p "Are you sure? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "❌ Aborted"
    exit 1
fi

echo ""
echo "🗑️  Step 1: Clearing Cloud SQL database..."
python /tmp/clear_database.py 2>&1 | grep -v "WARNING\|ALTS"

echo ""
echo "🗑️  Step 2: Deleting ALL GCS posters..."
gsutil -m rm -r ${BUCKET}/storage/posters/accepted/** 2>/dev/null || echo "   (Bucket already empty)"

echo ""
echo "✅ Reset complete! Database and GCS are now empty."
echo ""
echo "📤 Step 3: Uploading ORIGINAL images from images/ folder..."
echo ""

# Find all image files
IMAGES=($(find images/ -type f \( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" \) | head -20))

echo "Found ${#IMAGES[@]} images in images/ folder"
echo "Processing first 10 for testing..."
echo ""

UPLOADED=0
REJECTED=0

for i in "${!IMAGES[@]}"; do
    if [ $i -ge 10 ]; then
        break
    fi
    
    image="${IMAGES[$i]}"
    filename=$(basename "$image")
    num=$((i+1))
    
    echo "[$num/10] Uploading: $filename"
    
    response=$(curl -s -X POST \
        https://ingestion-api-940133235587.europe-west1.run.app/api/v1/upload \
        -F "file=@$image")
    
    accepted=$(echo $response | jq -r '.accepted')
    poster_id=$(echo $response | jq -r '.poster_id')
    vision=$(echo $response | jq -r '.vision_completed')
    time=$(echo $response | jq -r '.processing_time')
    
    if [ "$accepted" = "true" ]; then
        echo "   ✅ Accepted: ${poster_id:0:8}... (vision=$vision, ${time}s)"
        echo "   📨 Pub/Sub auto-triggered enrichment"
        UPLOADED=$((UPLOADED + 1))
    else:
        reason=$(echo $response | jq -r '.rejection_reason')
        echo "   ❌ Rejected: $reason"
        REJECTED=$((REJECTED + 1))
    fi
    
    echo ""
    sleep 2
done

echo ""
echo "✅ Upload batch complete!"
echo "   Uploaded: $UPLOADED posters"
echo "   Rejected: $REJECTED posters"
echo ""
echo "⏳ Waiting 60 seconds for Pub/Sub enrichment to complete..."
sleep 60

echo ""
echo "📊 Checking final status..."
python /tmp/check_db_status.py 2>&1 | grep -v "WARNING\|ALTS"

echo ""
echo "✅ Complete reset and re-upload finished!"
echo ""
echo "💡 To process more images:"
echo "   - Modify IMAGES array or remove 'head -20' limit"
echo "   - Change 'if [ \$i -ge 10 ]' to process more than 10"
echo ""
echo "💡 To save enriched outputs:"
echo "   poetry run python scripts/util/compile_enriched_json.py --latest --use-proxy --output outputs/latest.json"

