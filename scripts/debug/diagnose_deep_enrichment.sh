#!/bin/bash
# Diagnose why deep enrichment isn't finding posters

set -e

PROJECT_ID="localpulse-469114"
SERVICE_NAME="enrichment-worker"
REGION="europe-west1"

ENRICHMENT_URL=$(gcloud run services describe ${SERVICE_NAME} \
  --region=${REGION} \
  --project=${PROJECT_ID} \
  --format='value(status.url)')

echo "=========================================="
echo "Deep Enrichment Diagnosis"
echo "=========================================="
echo ""
echo "🔗 Service URL: ${ENRICHMENT_URL}"
echo ""

# Check if there's a diagnostic endpoint, or we need to query the database directly
echo "📊 Checking for posters that should be deep-enriched..."
echo ""
echo "This script checks:"
echo "  1. Posters with status 'enriched' that have vision_analysis"
echo "  2. Whether vision_analysis has extracted_entities"
echo "  3. Whether entities table has descriptions"
echo ""
echo "💡 To check database directly, run this SQL in Cloud SQL Console:"
echo ""
cat << 'EOF'
SELECT 
    p.poster_id,
    p.status,
    v.extracted_entities IS NOT NULL as has_vision,
    CASE 
        WHEN v.extracted_entities IS NULL THEN 'no vision data'
        WHEN v.extracted_entities = '[]'::jsonb THEN 'empty entities'
        ELSE 'has entities'
    END as entity_status,
    jsonb_array_length(v.extracted_entities) as entity_count,
    (SELECT COUNT(*) FROM entities e WHERE e.poster_id = p.poster_id AND e.entity_type != 'venue' AND e.description IS NOT NULL AND e.description != '') as enriched_entity_count
FROM posters p
LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
WHERE p.status IN ('pending_deep_enrichment', 'enriched')
ORDER BY p.created_at DESC
LIMIT 10;
EOF

echo ""
echo "🔍 Or check a specific poster by ID from the URL"
