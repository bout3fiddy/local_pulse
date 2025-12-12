-- ============================================================================
-- Reset Enrichment for Re-enrichment
-- ============================================================================
-- Purpose: Clear all enrichment data and reset posters to pending_pre_enrichment
-- Use when: Re-enriching all posters with new pipeline
-- ============================================================================

-- Clear vision_analysis for all remaining posters
DELETE FROM vision_analysis WHERE poster_id IN (SELECT poster_id FROM posters);

-- Clear entities for all remaining posters  
DELETE FROM entities WHERE poster_id IN (SELECT poster_id FROM posters);

-- Clear events for all remaining posters
DELETE FROM events WHERE poster_id IN (SELECT poster_id FROM posters);

-- Clear cost tracking data
DELETE FROM api_call_metrics WHERE poster_id IN (SELECT poster_id FROM posters);
DELETE FROM poster_costs WHERE poster_id IN (SELECT poster_id FROM posters);

-- Reset poster status to trigger Stage 2 (pre-enrichment)
-- Include all statuses: enriched, pending_deep_enrichment, and failed
UPDATE posters 
SET status = 'pending_pre_enrichment',
    enriched_at = NULL,
    vision_status = 'pending_vision',
    vision_completed_at = NULL,
    vision_model = NULL,
    enrichment_providers = ARRAY[]::TEXT[],
    cost_summary = NULL,
    failed_reason = NULL
WHERE status IN ('enriched', 'pending_deep_enrichment', 'failed');

-- Verify reset
SELECT 
    status,
    COUNT(*) as count
FROM posters
GROUP BY status
ORDER BY count DESC;

SELECT 'Reset complete! Posters are now ready for re-enrichment.' AS status;
