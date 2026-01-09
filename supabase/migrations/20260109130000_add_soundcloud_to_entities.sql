-- Add SoundCloud enrichment payload to entities
ALTER TABLE entities
    ADD COLUMN IF NOT EXISTS soundcloud JSONB DEFAULT '{}';

COMMENT ON COLUMN entities.soundcloud IS 'Artist SoundCloud data';
