-- Restore entities table for user-supplied entity data (people & places).
-- This is a lean version: no enrichment columns (spotify, google_places, etc.).
-- Entities are purely user-curated: name, type, description, role, links.

CREATE TABLE IF NOT EXISTS entities (
    entity_id    SERIAL PRIMARY KEY,
    poster_id    UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    entity_type  TEXT NOT NULL DEFAULT 'unknown',
    description  TEXT,
    event_role   TEXT,
    social_media JSONB DEFAULT '{}',
    urls         JSONB DEFAULT '[]',
    sort_order   INT NOT NULL DEFAULT 0,
    created_at   TIMESTAMPTZ DEFAULT now(),
    updated_at   TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_entities_poster_id ON entities(poster_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_entities_poster_name_type
    ON entities(poster_id, LOWER(TRIM(name)), entity_type);
