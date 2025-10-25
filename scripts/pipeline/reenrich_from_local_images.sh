#!/bin/bash
# Re-enrich Using LOCAL Original Images (Not GCS Cropped Ones)
#
# Purpose:
#    Upload original images from images/ folder to get fresh crops.
#    Avoids the 3% padding accumulation problem.
#    Does NOT clear database - adds new posters alongside existing ones.

set -e

cd /Users/swadhinnanda/Projects/git/local_pulse

echo "📤 Uploading ORIGINAL images from images/ folder..."
echo "   (These are uncropped originals, so padding will be done once)"
echo ""

# Get list of images
IMAGES=($(find images/ -type f \( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" \) | sort))

echo "Found ${#IMAGES[@]} total images"
echo ""
read -p "How many to upload? (1-${#IMAGES[@]}): " count

if ! [[ "$count" =~ ^[0-9]+$ ]] || [ "$count" -lt 1 ] || [ "$count" -gt "${#IMAGES[@]}" ]; then
    echo "❌ Invalid number"
    exit 1
fi

echo ""
echo "Uploading first $count images..."
echo ""

UPLOADED=0
REJECTED=0
DUPLICATES=0

for i in $(seq 0 $((count-1))); do
    image="${IMAGES[$i]}"
    filename=$(basename "$image")
    num=$((i+1))
    
    echo "[$num/$count] $filename"
    
    response=$(curl -s -X POST \
        https://ingestion-api-940133235587.europe-west1.run.app/api/v1/upload \
        -F "file=@$image")
    
    accepted=$(echo $response | jq -r '.accepted')
    poster_id=$(echo $response | jq -r '.poster_id')
    is_dup=$(echo $response | jq -r '.is_duplicate')
    vision=$(echo $response | jq -r '.vision_completed')
    time=$(echo $response | jq -r '.processing_time' | cut -d. -f1)
    
    if [ "$accepted" = "true" ]; then
        echo "  ✅ ${poster_id:0:12}... (${time}s, vision=$vision)"
        UPLOADED=$((UPLOADED + 1))
    elif [ "$is_dup" = "true" ]; then
        echo "  ⏭️  Duplicate (already in database)"
        DUPLICATES=$((DUPLICATES + 1))
    else
        reason=$(echo $response | jq -r '.rejection_reason')
        echo "  ❌ $reason"
        REJECTED=$((REJECTED + 1))
    fi
    
    sleep 1
done

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ Upload complete!"
echo "   Uploaded: $UPLOADED new posters"
echo "   Duplicates: $DUPLICATES (already enriched)"
echo "   Rejected: $REJECTED (not event posters)"
echo ""
echo "📨 Pub/Sub auto-triggered enrichment for $UPLOADED posters"
echo "⏳ Enrichment typically takes 15-30 seconds per poster"
echo ""
echo "💡 Check status:"
echo "   python /tmp/check_db_status.py"

