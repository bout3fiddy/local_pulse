-- Migration 003: Add spotify column to entities table
-- This enables storing Spotify API enrichment data for musical entities

ALTER TABLE entities
ADD COLUMN spotify JSONB DEFAULT '{}'::jsonb;

-- Add comment to document the column
COMMENT ON COLUMN entities.spotify IS 'Spotify API enrichment data for musical entities (JSONB format with url and top_tracks)';

-- Optional: Create an index for querying spotify data if needed in the future
-- CREATE INDEX idx_entities_spotify ON entities USING GIN (spotify);
