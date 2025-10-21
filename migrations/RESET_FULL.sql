-- ============================================================================
-- FULL DATABASE RESET
-- ============================================================================
-- Purpose: Drop all tables and recreate complete schema from scratch
-- Use when: Starting fresh or fixing schema corruption
-- ============================================================================

-- Drop all tables
DROP TABLE IF EXISTS entities CASCADE;
DROP TABLE IF EXISTS events CASCADE;
DROP TABLE IF EXISTS vision_analysis CASCADE;
DROP TABLE IF EXISTS enrichment_cache CASCADE;
DROP TABLE IF EXISTS posters CASCADE;

-- Recreate complete schema
CREATE TABLE posters (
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
    website_content TEXT DEFAULT '',
    sscd_embedding REAL[],
    embedding_model TEXT,
    embedding_extracted_at TIMESTAMP WITH TIME ZONE,
    perceptual_hash TEXT,
    status TEXT DEFAULT 'pending_enrichment',
    enriched_at TIMESTAMP WITH TIME ZONE,
    failed_reason TEXT,
    vision_status TEXT DEFAULT 'pending_vision',
    vision_completed_at TIMESTAMP WITH TIME ZONE,
    atmosphere_tags TEXT[],
    audience_tags TEXT[],
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE entities (
    entity_id SERIAL PRIMARY KEY,
    poster_id UUID REFERENCES posters(poster_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    entity_type TEXT,
    confidence NUMERIC DEFAULT 0.5,
    insights TEXT,
    is_musical BOOLEAN DEFAULT FALSE,
    description TEXT,
    search_query TEXT,
    social_media JSONB DEFAULT '{}'::jsonb,
    google_places JSONB DEFAULT '{}'::jsonb,
    spotify JSONB DEFAULT '{}'::jsonb,
    google_kg JSONB DEFAULT '{}'::jsonb,
    tavily JSONB DEFAULT '{}'::jsonb,
    google_cse JSONB DEFAULT '{}'::jsonb,
    enrichment_queries JSONB DEFAULT '{}'::jsonb,
    consolidation_flags JSONB DEFAULT '{}'::jsonb,
    enriched_at TIMESTAMP WITH TIME ZONE,
    enrichment_version TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(name, entity_type)
);

CREATE TABLE events (
    event_id SERIAL PRIMARY KEY,
    poster_id UUID REFERENCES posters(poster_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    schedule TEXT[],
    event_datetime TIMESTAMP WITH TIME ZONE,
    event_datetimes TIMESTAMP WITH TIME ZONE[],
    location TEXT,
    performers TEXT[],
    pricing JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE vision_analysis (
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
    website_content TEXT DEFAULT '',
    processing_time REAL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE enrichment_cache (
    cache_key TEXT PRIMARY KEY,
    response JSONB NOT NULL,
    fetched_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    ttl_expires_at TIMESTAMP WITH TIME ZONE
);

-- Create indexes
CREATE INDEX idx_posters_status ON posters(status);
CREATE INDEX idx_posters_vision_status ON posters(vision_status);
CREATE INDEX idx_entities_poster_id ON entities(poster_id);
CREATE INDEX idx_events_poster_id ON events(poster_id);
CREATE INDEX idx_enrichment_cache_ttl ON enrichment_cache(ttl_expires_at);
CREATE INDEX idx_entities_google_places ON entities USING gin(google_places);
CREATE INDEX idx_entities_spotify ON entities USING gin(spotify);

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS pg_trgm;

SELECT 'Full database reset complete!' AS status;

