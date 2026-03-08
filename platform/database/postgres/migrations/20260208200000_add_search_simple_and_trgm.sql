-- ============================================================================
-- SEARCH: LANGUAGE-AGNOSTIC FTS + TRIGRAM FUZZY MATCHING
-- ============================================================================
--
-- Goals:
-- - Add a 'simple' tsvector for language-agnostic full-text search.
-- - Add pg_trgm indexes for typo tolerance + partial matching on key fields.
--
-- Notes:
-- - We keep the existing english-based `search_tsv` for backward compatibility.
-- - The SPA search endpoint should query `search_tsv_simple`.
--

CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS "pg_trgm" SCHEMA extensions;

ALTER TABLE posters
    ADD COLUMN IF NOT EXISTS search_tsv_simple tsvector GENERATED ALWAYS AS (
        to_tsvector('simple', COALESCE(search_blob->>'full_text', ''))
    ) STORED;

CREATE INDEX IF NOT EXISTS idx_posters_search_tsv_simple
    ON posters USING gin(search_tsv_simple);

-- Trigram indexes for forgiving partial/typo matching.
CREATE INDEX IF NOT EXISTS idx_posters_search_blob_title_trgm
    ON posters USING gin ((LOWER(search_blob->>'title')) extensions.gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_posters_search_blob_venue_city_trgm
    ON posters USING gin ((LOWER(search_blob->>'venue_city')) extensions.gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_posters_search_blob_venue_name_trgm
    ON posters USING gin ((LOWER(search_blob->>'venue_name')) extensions.gin_trgm_ops);
