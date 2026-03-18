-- Migration: Add structured enrichment columns
-- Purpose: Store copywriter output in typed columns instead of monolithic markdown blob.
--          All new columns have defaults or are nullable for zero-downtime migration.

-- Structured enrichment columns on events
-- description (TEXT) already exists = the hook paragraph (hero text)
-- description_paragraphs = additional about-section paragraphs AFTER the hook
ALTER TABLE events
  ADD COLUMN IF NOT EXISTS description_paragraphs TEXT[] DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS genre_tags TEXT[] DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS vibe_tags TEXT[] DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS type_tags TEXT[] DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS lineup_text TEXT,
  ADD COLUMN IF NOT EXISTS embed_urls JSONB DEFAULT '[]'::jsonb;

-- Entity URLs: curated display links per entity
ALTER TABLE entities
  ADD COLUMN IF NOT EXISTS urls JSONB DEFAULT '[]'::jsonb;

-- Copywriter version tracker on posters
-- NULL = legacy markdown only, 'structured_v1' = new structured output
ALTER TABLE posters
  ADD COLUMN IF NOT EXISTS copywriter_version TEXT;
