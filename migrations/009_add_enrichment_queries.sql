-- Migration 009: Add Enrichment Queries and Event Type Tracking
-- Purpose: Store generated queries for debugging and denormalize event_type for indexing
-- Date: 2025-10-19

-- Store generated queries in entities table for debugging and analysis
ALTER TABLE entities ADD COLUMN IF NOT EXISTS enrichment_queries JSONB;

COMMENT ON COLUMN entities.enrichment_queries IS 
'Stores the actual search queries used during enrichment for debugging and analysis. 
Format: {"spotify_query": "...", "google_cse_query": "...", "strategy_used": "music"}';

-- Store event_type in vision_analysis for quick access and indexing
-- (Already in vision_context JSONB, but denormalize for performance)
ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS event_type TEXT;

CREATE INDEX IF NOT EXISTS idx_vision_event_type 
ON vision_analysis(event_type);

CREATE INDEX IF NOT EXISTS idx_entities_enrichment_queries 
ON entities USING GIN (enrichment_queries);

COMMENT ON COLUMN vision_analysis.event_type IS 
'Denormalized event type from vision_context for quick filtering and indexing.
Values: music, activism, art, educational, market, community, general';

-- Add index on entities for faster enrichment status queries
CREATE INDEX IF NOT EXISTS idx_entities_enriched_status 
ON entities(enriched_at) 
WHERE enriched_at IS NOT NULL;

-- Update existing rows to extract event_type from vision_context
DO $$
BEGIN
    -- Extract event_type from JSONB vision_context if it exists
    UPDATE vision_analysis
    SET event_type = COALESCE(
        vision_context->>'event_type',
        'general'
    )
    WHERE event_type IS NULL;
    
    RAISE NOTICE 'Updated event_type for existing vision_analysis rows';
END $$;

