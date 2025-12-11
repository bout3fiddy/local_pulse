#!/bin/bash
# Fix venue resolution for a specific poster by re-running Stage 2 with force mode

set -e

POSTER_ID="86fc06c2-b9cc-4052-94d3-cc0204cc7482"
ENRICHMENT_URL="https://enrichment-worker-adwymjh2pa-ew.a.run.app"

echo "=========================================="
echo "Fix Venue Resolution"
echo "=========================================="
echo ""
echo "Poster ID: ${POSTER_ID}"
echo ""

# First, check if we can add a location_hint via SQL
echo "💡 To fix venue resolution, you can:"
echo ""
echo "1. Add a location_hint to the poster via SQL:"
echo ""
cat << EOF
UPDATE posters
SET location_hint = 'Amsterdam, Netherlands'
WHERE poster_id = '${POSTER_ID}';
EOF
echo ""
echo "2. Then re-run Stage 2 (pre-enrichment) to resolve the venue:"
echo ""
echo "   curl -X POST \"${ENRICHMENT_URL}/pre-enrich\" \\"
echo "     -H \"Content-Type: application/json\" \\"
echo "     -d '{\"poster_id\": \"${POSTER_ID}\"}'"
echo ""
echo "3. Check the venue was resolved:"
echo ""
echo "   Run this SQL to check:"
cat << 'EOF'
SELECT 
    p.poster_id,
    p.location_hint,
    e.name as venue_name,
    e.entity_type,
    e.google_places->>'formatted_address' as address,
    e.google_places->>'place_id' as place_id
FROM posters p
LEFT JOIN entities e ON p.poster_id = e.poster_id AND e.entity_type = 'venue'
WHERE p.poster_id = '86fc06c2-b9cc-4052-94d3-cc0204cc7482';
EOF
echo ""
