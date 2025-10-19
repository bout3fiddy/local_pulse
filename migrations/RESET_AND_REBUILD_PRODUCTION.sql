-- ============================================================================
-- PRODUCTION DATABASE RESET & REBUILD
-- ============================================================================
-- Purpose: Drop all tables and recreate with complete schema including
--          new website_content columns for QR + website scraping feature
--
-- EXECUTE THIS IN CLOUD CONSOLE SQL EDITOR:
-- https://console.cloud.google.com/sql/instances/de-onderbuik-db/overview?project=localpulse-469114
-- ============================================================================

-- Step 1: Drop all existing tables
DROP TABLE IF EXISTS entities CASCADE;
DROP TABLE IF EXISTS events CASCADE;
DROP TABLE IF EXISTS vision_analysis CASCADE;
DROP TABLE IF EXISTS enrichment_cache CASCADE;
DROP TABLE IF EXISTS posters CASCADE;

-- Step 2: Recreate schema from migrations

-- From 001_initial_schema.sql
CREATE TABLE IF NOT EXISTS posters (
    poster_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    text_hash VARCHAR(64) UNIQUE NOT NULL,
    file_path TEXT NOT NULL,
    processing_date TIMESTAMP WITH TIME ZONE,
    total_processing_time INTERVAL,
    vision_model TEXT,
    enrichment_providers TEXT[],
    extracted_text TEXT,
    word_count INTEGER,
    ocr_confidence NUMERIC,
    ocr_processing_time INTERVAL,
    ocr_strategy TEXT,
    overall_theme TEXT,
    visual_style TEXT,
    target_audience TEXT,
    atmosphere TEXT,
    notable_clues TEXT[],
    poster_text TEXT,
    website_url TEXT,
    website_source TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS entities (
    entity_id SERIAL PRIMARY KEY,
    poster_id UUID REFERENCES posters(poster_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    entity_type TEXT,
    confidence NUMERIC DEFAULT 0.5,
    insights TEXT,
    is_musical BOOLEAN DEFAULT FALSE,
    description TEXT,
    search_query TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(name, entity_type)
);

CREATE TABLE IF NOT EXISTS events (
    event_id SERIAL PRIMARY KEY,
    poster_id UUID REFERENCES posters(poster_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    schedule TEXT[],
    location TEXT,
    performers TEXT[],
    pricing JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- From 002_add_google_places.sql
ALTER TABLE entities ADD COLUMN IF NOT EXISTS social_media JSONB DEFAULT '{}'::jsonb;
ALTER TABLE entities ADD COLUMN IF NOT EXISTS google_places JSONB DEFAULT '{}'::jsonb;

-- From 003_add_spotify.sql
ALTER TABLE entities ADD COLUMN IF NOT EXISTS spotify JSONB DEFAULT '{}'::jsonb;

-- From 004_add_sscd_embeddings_simple.sql
ALTER TABLE posters ADD COLUMN IF NOT EXISTS sscd_embedding REAL[];
ALTER TABLE posters ADD COLUMN IF NOT EXISTS embedding_model TEXT;
ALTER TABLE posters ADD COLUMN IF NOT EXISTS embedding_extracted_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE posters ADD COLUMN IF NOT EXISTS perceptual_hash TEXT;

-- From 005_add_status_field.sql
ALTER TABLE posters ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'pending_enrichment';
ALTER TABLE posters ADD COLUMN IF NOT EXISTS enriched_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE posters ADD COLUMN IF NOT EXISTS failed_reason TEXT;

-- From 006_add_provider_columns.sql
ALTER TABLE entities ADD COLUMN IF NOT EXISTS google_kg JSONB DEFAULT '{}'::jsonb;
ALTER TABLE entities ADD COLUMN IF NOT EXISTS tavily JSONB DEFAULT '{}'::jsonb;

-- From 007_add_structured_datetimes.sql
ALTER TABLE events ADD COLUMN IF NOT EXISTS event_datetime TIMESTAMP WITH TIME ZONE;
ALTER TABLE events ADD COLUMN IF NOT EXISTS event_datetimes TIMESTAMP WITH TIME ZONE[];

-- From 008_add_vision_analysis.sql
CREATE TABLE IF NOT EXISTS vision_analysis (
    poster_id UUID PRIMARY KEY REFERENCES posters(poster_id) ON DELETE CASCADE,
    vision_model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    vision_result JSONB NOT NULL,
    poster_text TEXT,
    text_hash VARCHAR(64),
    extracted_entities JSONB,
    extracted_events JSONB,
    vision_context JSONB,
    event_type TEXT,
    processing_time REAL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

ALTER TABLE posters ADD COLUMN IF NOT EXISTS vision_status TEXT DEFAULT 'pending_vision';
ALTER TABLE posters ADD COLUMN IF NOT EXISTS vision_completed_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE posters ADD COLUMN IF NOT EXISTS atmosphere_tags TEXT[];
ALTER TABLE posters ADD COLUMN IF NOT EXISTS audience_tags TEXT[];

-- From 009_add_enrichment_queries.sql
ALTER TABLE entities ADD COLUMN IF NOT EXISTS google_cse JSONB DEFAULT '{}'::jsonb;
ALTER TABLE entities ADD COLUMN IF NOT EXISTS enrichment_queries JSONB DEFAULT '{}'::jsonb;
ALTER TABLE entities ADD COLUMN IF NOT EXISTS enriched_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE entities ADD COLUMN IF NOT EXISTS enrichment_version TEXT;

CREATE TABLE IF NOT EXISTS enrichment_cache (
    cache_key TEXT PRIMARY KEY,
    response JSONB NOT NULL,
    fetched_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    ttl_expires_at TIMESTAMP WITH TIME ZONE
);

-- From 010_add_website_content.sql (NEW!)
ALTER TABLE posters ADD COLUMN IF NOT EXISTS website_content TEXT DEFAULT '';

COMMENT ON COLUMN posters.website_content IS 
'LLM-synthesized event context from website scraped during vision stage';

-- From 011_add_website_content_to_vision.sql (NEW!)
ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS website_content TEXT DEFAULT '';

COMMENT ON COLUMN vision_analysis.website_content IS 
'LLM-synthesized event context from website scraped during vision stage';

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_posters_status ON posters(status);
CREATE INDEX IF NOT EXISTS idx_posters_vision_status ON posters(vision_status);
CREATE INDEX IF NOT EXISTS idx_entities_poster_id ON entities(poster_id);
CREATE INDEX IF NOT EXISTS idx_events_poster_id ON events(poster_id);
CREATE INDEX IF NOT EXISTS idx_enrichment_cache_ttl ON enrichment_cache(ttl_expires_at);

-- Enable pg_trgm extension for similarity searches
CREATE EXTENSION IF NOT EXISTS pg_trgm;

SELECT 'Schema reset complete!' AS status;

