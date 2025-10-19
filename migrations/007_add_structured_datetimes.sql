-- Migration 007: Add structured datetime extraction and tag arrays
-- Required by MAK-27: Fix Event Sorting with Database-First Approach

-- Add datetime columns to events table
ALTER TABLE events 
ADD COLUMN IF NOT EXISTS event_datetime TIMESTAMPTZ,
ADD COLUMN IF NOT EXISTS event_datetimes TIMESTAMPTZ[];

-- Add tag arrays to posters table (replacing text fields)
ALTER TABLE posters 
ADD COLUMN IF NOT EXISTS atmosphere_tags TEXT[],
ADD COLUMN IF NOT EXISTS audience_tags TEXT[];

-- Add indexes for performance
CREATE INDEX IF NOT EXISTS idx_events_datetime ON events (event_datetime DESC NULLS LAST);
CREATE INDEX IF NOT EXISTS idx_posters_atmosphere_tags ON posters USING GIN (atmosphere_tags);
CREATE INDEX IF NOT EXISTS idx_posters_audience_tags ON posters USING GIN (audience_tags);
CREATE INDEX IF NOT EXISTS idx_entities_confidence ON entities (confidence) WHERE confidence >= 0.90;

-- Comments for documentation
COMMENT ON COLUMN events.event_datetime IS 'Primary event datetime in ISO 8601 format with timezone';
COMMENT ON COLUMN events.event_datetimes IS 'Array of all datetimes for multi-day events';
COMMENT ON COLUMN posters.atmosphere_tags IS 'Array of atmosphere tags (replaces atmosphere TEXT field)';
COMMENT ON COLUMN posters.audience_tags IS 'Array of audience tags (replaces target_audience TEXT field)';

