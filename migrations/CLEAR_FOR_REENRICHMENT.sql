-- Clear Database for Entity Type Re-enrichment
-- 
-- Purpose: Prepare database for complete re-enrichment with standardized entity types
-- 
-- This script:
-- 1. Clears all enrichment data (Stage 3 output)
-- 2. Clears all vision analysis data (Stage 2 output)
-- 3. Resets posters to 'ingested' status for re-processing
--
-- WARNING: This is a destructive operation! All enrichment data will be lost.
-- Ensure you have a backup before running this script.

BEGIN;

-- Step 1: Clear enrichment data (Stage 3 output)
-- Remove all entity enrichment data but keep the entity records
UPDATE entities 
SET 
    description = NULL,
    search_query = NULL,
    social_media = NULL,
    google_places = NULL,
    spotify = NULL,
    google_kg = NULL,
    enriched_at = NULL
WHERE enriched_at IS NOT NULL;

-- Or for a complete fresh start, delete all entities
DELETE FROM entities;

-- Step 2: Clear vision output (Stage 2 output)
-- Reset vision status on posters
UPDATE posters
SET
    vision_status = 'pending',
    vision_completed_at = NULL
WHERE vision_status IN ('completed', 'failed');

-- Delete all vision analysis records
DELETE FROM vision_analysis;

-- Step 3: Reset posters to ready for Stage 2
-- Change status from 'vision_completed' or 'enriched' back to 'ingested'
UPDATE posters
SET status = 'ingested'
WHERE status IN ('vision_completed', 'enriched');

-- Step 4: Verify clean slate
SELECT 
    'Poster Status' as metric,
    status, 
    COUNT(*) as count
FROM posters 
GROUP BY status
UNION ALL
SELECT 
    'Entities' as metric,
    'total' as status,
    COUNT(*) as count
FROM entities
UNION ALL
SELECT 
    'Vision Analysis' as metric,
    'total' as status,
    COUNT(*) as count
FROM vision_analysis;

COMMIT;

-- Expected results after running this script:
-- - posters table: All status should be 'ingested'
-- - entities table: 0 records (if DELETE used) or all enrichment fields NULL
-- - vision_analysis table: 0 records
-- 
-- Next steps:
-- 1. Deploy updated code with EntityType enum
-- 2. Run Stage 2 (Vision) re-enrichment
-- 3. Run Stage 3 (Enrichment) re-enrichment
-- 4. Verify entity types are standardized

