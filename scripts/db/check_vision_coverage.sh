#!/bin/bash
# Check vision analysis coverage using Cloud Run service

set -e

PROJECT_ID="localpulse-469114"
REGION="europe-west1"

echo "🔍 Checking vision analysis coverage via Cloud SQL..."
echo ""

# Use gcloud to execute SQL query
gcloud sql connect de-onderbuik-db --user=postgres --project=$PROJECT_ID << 'EOF'
-- Check poster and vision_analysis status
SELECT 
    'Total posters' as metric,
    COUNT(*)::text as count
FROM posters
UNION ALL
SELECT 
    'Posters with vision_analysis',
    COUNT(DISTINCT v.poster_id)::text
FROM vision_analysis v
UNION ALL
SELECT 
    'Posters WITHOUT vision_analysis',
    (COUNT(DISTINCT p.poster_id) - COUNT(DISTINCT v.poster_id))::text
FROM posters p
LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
UNION ALL
SELECT 
    'Status=pending_enrichment',
    COUNT(*)::text
FROM posters
WHERE status = 'pending_enrichment'
UNION ALL
SELECT 
    'Ready to enrich (pending + has vision)',
    COUNT(*)::text
FROM posters p
JOIN vision_analysis v ON p.poster_id = v.poster_id
WHERE p.status = 'pending_enrichment';

-- Show sample of posters needing vision analysis
\echo ''
\echo '📋 Sample posters WITHOUT vision_analysis:'
SELECT 
    p.poster_id,
    p.file_path,
    p.status
FROM posters p
LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
WHERE v.poster_id IS NULL
LIMIT 5;

\q
EOF

echo ""
echo "✅ Query complete"

