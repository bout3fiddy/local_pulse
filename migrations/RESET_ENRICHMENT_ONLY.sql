-- ============================================================================
-- ENRICHMENT-ONLY RESET (Stage 3)
-- ============================================================================
-- Purpose: Clear enrichment results and reset posters for Stage 3 rerun
-- Use when: Testing new enrichment strategies/providers without rerunning vision
-- Preserves: Posters table, vision_analysis (Stage 2 output intact)
-- ============================================================================

-- Clear enrichment results
DELETE FROM entities;
DELETE FROM events;

-- Optional: Clear enrichment cache to force fresh API calls
DELETE FROM enrichment_cache;

-- Reset enrichment status flags
UPDATE posters
SET status = 'pending_enrichment',
    enriched_at = NULL,
    failed_reason = NULL;

SELECT 'Enrichment reset complete - posters ready for Stage 3 reprocessing' AS status;

