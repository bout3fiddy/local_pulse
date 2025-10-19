-- Reset Cloud SQL data for full re-enrichment with new schema
-- MAK-27: Add structured datetimes and confidence filtering

-- Step 1: Delete all events (will be re-extracted with datetime fields)
DELETE FROM events;

-- Step 2: Clear enrichment data from entities (keep entity names/types for dedup)
UPDATE entities SET 
    social_media = NULL,
    spotify = NULL,
    google_places = NULL,
    google_kg = NULL,
    google_cse = NULL,
    tavily = NULL,
    description = NULL,
    search_query = NULL,
    enriched_at = NULL,
    enrichment_version = NULL;

-- Step 3: Reset all posters to pending_enrichment
UPDATE posters 
SET status = 'pending_enrichment',
    enriched_at = NULL,
    atmosphere_tags = NULL,
    audience_tags = NULL
WHERE status = 'enriched';

-- Verify reset
SELECT 
    COUNT(*) FILTER (WHERE status = 'pending_enrichment') as pending_count,
    COUNT(*) FILTER (WHERE status = 'enriched') as enriched_count,
    COUNT(*) as total_posters
FROM posters;

