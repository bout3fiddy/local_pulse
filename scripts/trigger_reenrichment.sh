#!/bin/bash
# Trigger re-enrichment for all pending posters

set -e

ENRICHMENT_URL=$(gcloud run services describe enrichment-worker \
  --region=europe-west1 \
  --project=localpulse-469114 \
  --format='value(status.url)')

echo "🚀 Triggering re-enrichment..."
echo "   Enrichment Worker: ${ENRICHMENT_URL}"
echo ""

# Stage 2: Pre-enrichment
echo "📊 Stage 2: Pre-enrichment (vision analysis, venue resolution)..."
STAGE2_COUNT=0
while true; do
  RESPONSE=$(curl -s -X POST "${ENRICHMENT_URL}/pre-enrich")
  
  # Use jq if available, otherwise fall back to grep
  if command -v jq &> /dev/null; then
    PROCESSED=$(echo "$RESPONSE" | jq -r '.processed // 0')
    SUCCESSFUL=$(echo "$RESPONSE" | jq -r '.successful // 0')
    FAILED=$(echo "$RESPONSE" | jq -r '.failed // 0')
  else
    PROCESSED=$(echo "$RESPONSE" | grep -o '"processed":[0-9]*' | cut -d: -f2 || echo "0")
    SUCCESSFUL=$(echo "$RESPONSE" | grep -o '"successful":[0-9]*' | cut -d: -f2 || echo "0")
    FAILED=$(echo "$RESPONSE" | grep -o '"failed":[0-9]*' | cut -d: -f2 || echo "0")
  fi
  
  if [ -z "$PROCESSED" ] || [ "$PROCESSED" = "0" ]; then
    break
  fi
  
  STAGE2_COUNT=$((STAGE2_COUNT + PROCESSED))
  echo "   Processed: ${PROCESSED} (successful: ${SUCCESSFUL}, failed: ${FAILED})"
  
  # Show errors if any
  if [ "$FAILED" -gt "0" ] && command -v jq &> /dev/null; then
    echo "$RESPONSE" | jq -r '.errors[]? | "      ❌ \(.poster_id): \(.error)"' | head -5
  fi
  
  sleep 2
done

echo "✅ Stage 2 complete! Total processed: ${STAGE2_COUNT}"
echo ""

# Stage 3: Deep enrichment
echo "🎯 Stage 3: Deep enrichment (entity enrichment with new tags)..."
STAGE3_COUNT=0
while true; do
  RESPONSE=$(curl -s -X POST "${ENRICHMENT_URL}/deep-enrich")
  
  # Use jq if available, otherwise fall back to grep
  if command -v jq &> /dev/null; then
    PROCESSED=$(echo "$RESPONSE" | jq -r '.processed // 0')
    SUCCESSFUL=$(echo "$RESPONSE" | jq -r '.successful // 0')
    FAILED=$(echo "$RESPONSE" | jq -r '.failed // 0')
  else
    PROCESSED=$(echo "$RESPONSE" | grep -o '"processed":[0-9]*' | cut -d: -f2 || echo "0")
    SUCCESSFUL=$(echo "$RESPONSE" | grep -o '"successful":[0-9]*' | cut -d: -f2 || echo "0")
    FAILED=$(echo "$RESPONSE" | grep -o '"failed":[0-9]*' | cut -d: -f2 || echo "0")
  fi
  
  if [ -z "$PROCESSED" ] || [ "$PROCESSED" = "0" ]; then
    break
  fi
  
  STAGE3_COUNT=$((STAGE3_COUNT + PROCESSED))
  echo "   Processed: ${PROCESSED} (successful: ${SUCCESSFUL}, failed: ${FAILED})"
  
  # Show errors if any
  if [ "$FAILED" -gt "0" ] && command -v jq &> /dev/null; then
    echo "$RESPONSE" | jq -r '.errors[]? | "      ❌ \(.poster_id): \(.error)"' | head -5
  fi
  
  sleep 2
done

echo "✅ Stage 3 complete! Total processed: ${STAGE3_COUNT}"
echo ""
echo "🎉 Re-enrichment complete!"
echo "   Stage 2: ${STAGE2_COUNT} posters"
echo "   Stage 3: ${STAGE3_COUNT} posters"
