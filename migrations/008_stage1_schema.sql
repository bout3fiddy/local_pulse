-- ============================================================================
-- STAGE 1 SCHEMA MIGRATION
-- ============================================================================
-- Purpose: Add new columns for Stage 1 user inputs and create entity_cache table
-- Use when: Implementing Stage 1 of the 3-stage pipeline architecture
-- ============================================================================

-- New columns for user inputs
ALTER TABLE posters ADD COLUMN IF NOT EXISTS user_provided_url TEXT;
ALTER TABLE posters ADD COLUMN IF NOT EXISTS location_hint TEXT;
ALTER TABLE posters ADD COLUMN IF NOT EXISTS extra_context TEXT;
ALTER TABLE posters ADD COLUMN IF NOT EXISTS ticketing_url TEXT;
ALTER TABLE posters ADD COLUMN IF NOT EXISTS region VARCHAR(10) DEFAULT 'NL';
ALTER TABLE posters ADD COLUMN IF NOT EXISTS context_doc TEXT;
ALTER TABLE posters ADD COLUMN IF NOT EXISTS venue_data JSONB;

-- Create entity_cache table for Stage 3 (Deep Enrichment)
-- This table stores enriched entity data to avoid re-enriching the same entities
CREATE TABLE IF NOT EXISTS entity_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    normalized_name TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    region TEXT NOT NULL DEFAULT 'NL',
    data JSONB NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    last_enriched_at TIMESTAMPTZ DEFAULT NOW(),
    enrichment_version TEXT,
    hit_count INTEGER DEFAULT 0,
    UNIQUE(normalized_name, entity_type, region)
);

CREATE INDEX IF NOT EXISTS idx_entity_cache_lookup 
    ON entity_cache(normalized_name, entity_type, region);

SELECT 'Stage 1 schema migration complete!' AS status;
