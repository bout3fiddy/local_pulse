#!/bin/bash
#
# Trigger Production Vision & Enrichment Processing
#
# Run this after posters are populated in database

set -e

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

VISION_URL="https://vision-worker-940133235587.europe-west1.run.app"
ENRICHMENT_URL="https://enrichment-worker-940133235587.europe-west1.run.app"

echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${CYAN}  TRIGGER PRODUCTION PROCESSING${NC}"
echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""

# Process in batches
BATCH_COUNT=10

echo -e "${YELLOW}🎬 Triggering Vision Worker (Stage 2)...${NC}"
echo "Processing in $BATCH_COUNT batches..."
echo ""

for i in $(seq 1 $BATCH_COUNT); do
    echo -e "${CYAN}Batch $i/$BATCH_COUNT${NC}"
    RESPONSE=$(curl -s -X POST "$VISION_URL/process" -H "Content-Type: application/json" -d '{}')
    echo "  Response: $RESPONSE"
    
    # Parse response
    PROCESSED=$(echo $RESPONSE | grep -o '"processed":[0-9]*' | cut -d':' -f2)
    
    if [ "$PROCESSED" = "0" ]; then
        echo -e "${GREEN}  ✅ No more posters to process${NC}"
        break
    fi
    
    sleep 2
done

echo ""
echo -e "${YELLOW}🎨 Triggering Enrichment Worker (Stage 3)...${NC}"
echo "Processing in $BATCH_COUNT batches..."
echo ""

for i in $(seq 1 $BATCH_COUNT); do
    echo -e "${CYAN}Batch $i/$BATCH_COUNT${NC}"
    RESPONSE=$(curl -s -X POST "$ENRICHMENT_URL/process" -H "Content-Type: application/json" -d '{}')
    echo "  Response: $RESPONSE"
    
    PROCESSED=$(echo $RESPONSE | grep -o '"processed":[0-9]*' | cut -d':' -f2)
    
    if [ "$PROCESSED" = "0" ]; then
        echo -e "${GREEN}  ✅ No more posters to enrich${NC}"
        break
    fi
    
    sleep 2
done

echo ""
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${GREEN}  ✅ Processing Complete!${NC}"
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""
echo "Next: Verify results with compile_enriched_json.py"

