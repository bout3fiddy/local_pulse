-- Migration 002: Add google_places column to entities table
-- This enables storing Google Places API enrichment data for venue entities

ALTER TABLE entities 
ADD COLUMN google_places JSONB DEFAULT '{}'::jsonb;

-- Add comment to document the column
COMMENT ON COLUMN entities.google_places IS 'Google Places API enrichment data for venue entities (JSONB format)';

-- Optional: Create an index for querying google_places data if needed in the future
-- CREATE INDEX idx_entities_google_places ON entities USING GIN (google_places);
