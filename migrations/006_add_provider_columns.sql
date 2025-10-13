-- Migration 006: Add provider-specific columns to entities table
-- Required by database-first enrichment workflow

-- Add provider-specific JSONB columns for storing enrichment data
ALTER TABLE entities 
ADD COLUMN IF NOT EXISTS google_places JSONB DEFAULT '{}',
ADD COLUMN IF NOT EXISTS spotify JSONB DEFAULT '{}',
ADD COLUMN IF NOT EXISTS google_kg JSONB DEFAULT '{}',
ADD COLUMN IF NOT EXISTS tavily JSONB DEFAULT '{}',
ADD COLUMN IF NOT EXISTS google_cse JSONB DEFAULT '{}';

-- Add indexes for querying provider data
CREATE INDEX IF NOT EXISTS idx_entities_google_places ON entities USING gin(google_places);
CREATE INDEX IF NOT EXISTS idx_entities_spotify ON entities USING gin(spotify);

-- Comments for documentation
COMMENT ON COLUMN entities.google_places IS 'Google Places enrichment data (venue info)';
COMMENT ON COLUMN entities.spotify IS 'Spotify enrichment data (artist info)';
COMMENT ON COLUMN entities.google_kg IS 'Google Knowledge Graph data';
COMMENT ON COLUMN entities.tavily IS 'Tavily search results';
COMMENT ON COLUMN entities.google_cse IS 'Google Custom Search results';

