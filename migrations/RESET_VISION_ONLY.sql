-- ============================================================================
-- VISION-ONLY RESET (Stage 2)
-- ============================================================================
-- Purpose: Clear vision analysis results and reset posters for Stage 2 rerun
-- Use when: Testing new vision models/prompts without losing enrichment data
-- Preserves: Posters table, entities, events (enrichment data intact)
-- ============================================================================

-- Clear vision analysis results
DELETE FROM vision_analysis;

-- Reset vision status flags
UPDATE posters
SET vision_status = 'pending_vision',
    vision_completed_at = NULL;

-- Clear vision-related metadata from posters
UPDATE posters
SET poster_text = NULL,
    overall_theme = NULL,
    visual_style = NULL,
    atmosphere = NULL,
    atmosphere_tags = NULL,
    audience_tags = NULL,
    website_content = NULL
WHERE vision_status = 'pending_vision';

SELECT 'Vision reset complete - posters ready for Stage 2 reprocessing' AS status;

