-- Initial schema for Local Pulse database
-- Based on railway_postgres_event_cache.md recipe

-- Primary poster table - stores raw extraction results
CREATE TABLE posters (
    poster_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    text_hash TEXT UNIQUE NOT NULL, -- The hash from cpu_ocr.text_hash for deduplication
    file_path TEXT,
    processing_date TIMESTAMPTZ NOT NULL,
    total_processing_time INTERVAL,
    vision_model TEXT NOT NULL,
    enrichment_providers TEXT[] NOT NULL,
    
    -- OCR data
    extracted_text TEXT,
    word_count INTEGER,
    ocr_confidence NUMERIC(8,4),
    ocr_processing_time INTERVAL,
    ocr_strategy TEXT,
    
    -- Vision analysis
    overall_theme TEXT,
    visual_style TEXT,
    target_audience TEXT,
    atmosphere TEXT,
    notable_clues TEXT[],
    
    -- Clean extracted poster text
    poster_text TEXT,
    
    -- Website info (if available)
    website_url TEXT,
    website_source TEXT,
    
    -- Perceptual hash for visual similarity (deduplication enhancement)
    perceptual_hash TEXT,
    
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Entities table - normalized from JSON entities array
CREATE TABLE entities (
    entity_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    entity_type TEXT NOT NULL, -- Artist, Venue, Artist Collective, etc.
    confidence NUMERIC(3,2) NOT NULL, -- 0.00 to 1.00
    insights TEXT,
    is_musical BOOLEAN NOT NULL DEFAULT FALSE,
    description TEXT,
    search_query TEXT,
    
    -- Social media (JSONB for flexibility)
    social_media JSONB,
    
    -- Enrichment tracking
    enriched_at TIMESTAMPTZ,
    enrichment_version TEXT,
    
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Events table - normalized from JSON events array  
CREATE TABLE events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    schedule TEXT[], -- Array of schedule strings like "28 SEPTEMBER 11:00 - 17:00"
    location TEXT,
    performers TEXT[], -- Array of performer names
    pricing JSONB, -- Store pricing info as JSON (can be empty array)
    
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Enrichment cache for external API calls
CREATE TABLE enrichment_cache (
    cache_key TEXT PRIMARY KEY,
    response JSONB NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ttl_expires_at TIMESTAMPTZ NOT NULL
);

-- Indexes for performance
CREATE INDEX idx_posters_text_hash ON posters (text_hash);
CREATE INDEX idx_posters_processing_date ON posters (processing_date);
CREATE INDEX idx_posters_perceptual_hash ON posters (perceptual_hash);

CREATE INDEX idx_entities_poster_id ON entities (poster_id);
CREATE INDEX idx_entities_name_type ON entities (LOWER(name), entity_type);
CREATE INDEX idx_entities_enriched_at ON entities (enriched_at);

CREATE INDEX idx_events_poster_id ON events (poster_id);
CREATE INDEX idx_events_title ON events (title);

CREATE INDEX idx_enrichment_cache_ttl ON enrichment_cache (ttl_expires_at);

-- Add similarity support for entity matching (requires PostgreSQL with pg_trgm)
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Add unique constraint for entity deduplication
ALTER TABLE entities ADD CONSTRAINT entities_name_type_unique UNIQUE (name, entity_type);
