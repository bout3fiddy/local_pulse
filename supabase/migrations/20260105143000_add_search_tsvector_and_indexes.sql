-- ============================================================================
-- SEARCH TSVECTOR + FILTER INDEX OPTIMIZATIONS
-- ============================================================================

ALTER TABLE posters
    ADD COLUMN IF NOT EXISTS search_tsv tsvector GENERATED ALWAYS AS (
        to_tsvector('english', COALESCE(search_blob->>'full_text', ''))
    ) STORED;

CREATE INDEX IF NOT EXISTS idx_posters_search_tsv
    ON posters USING gin(search_tsv);

CREATE INDEX IF NOT EXISTS idx_posters_search_blob_venue_city_lower
    ON posters ((LOWER(search_blob->>'venue_city')));

CREATE INDEX IF NOT EXISTS idx_posters_search_blob_event_type_lower
    ON posters ((LOWER(search_blob->>'event_type')));

CREATE INDEX IF NOT EXISTS idx_posters_search_blob_venue_name_lower
    ON posters ((LOWER(search_blob->>'venue_name')));
