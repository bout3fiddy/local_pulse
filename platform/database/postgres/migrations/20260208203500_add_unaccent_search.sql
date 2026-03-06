-- ============================================================================
-- SEARCH: ACCENT FOLDING (UNACCENT) SUPPORT
-- ============================================================================
--
-- Goals:
-- - Make search accent-insensitive for common UX cases (e.g., "cafe" vs "café").
-- - Keep query-time costs low by indexing unaccented expressions.
--
-- Notes:
-- - Postgres `unaccent` is not immutable; indexes require immutable expressions.
--   We provide a thin immutable wrapper. This is a common pragmatic approach:
--   it assumes the unaccent rules do not change at runtime.
-- - We keep existing non-unaccent indexes/columns for backward compatibility.
--

CREATE EXTENSION IF NOT EXISTS "unaccent" SCHEMA extensions;

-- Immutable wrapper for indexable accent folding.
CREATE OR REPLACE FUNCTION public.immutable_unaccent(input text)
RETURNS text
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
AS $$
    SELECT extensions.unaccent(input);
$$;

-- Accent-folded, language-agnostic TSVECTOR for full-text search.
ALTER TABLE posters
    ADD COLUMN IF NOT EXISTS search_tsv_simple_unaccent tsvector GENERATED ALWAYS AS (
        to_tsvector(
            'simple',
            public.immutable_unaccent(COALESCE(search_blob->>'full_text', ''))
        )
    ) STORED;

CREATE INDEX IF NOT EXISTS idx_posters_search_tsv_simple_unaccent
    ON posters USING gin(search_tsv_simple_unaccent);

-- Trigram indexes for forgiving partial/typo matching, accent-insensitive.
CREATE INDEX IF NOT EXISTS idx_posters_search_blob_title_unaccent_trgm
    ON posters USING gin (
        (public.immutable_unaccent(COALESCE(LOWER(search_blob->>'title'), ''))) extensions.gin_trgm_ops
    );

CREATE INDEX IF NOT EXISTS idx_posters_search_blob_venue_city_unaccent_trgm
    ON posters USING gin (
        (public.immutable_unaccent(COALESCE(LOWER(search_blob->>'venue_city'), ''))) extensions.gin_trgm_ops
    );

CREATE INDEX IF NOT EXISTS idx_posters_search_blob_venue_name_unaccent_trgm
    ON posters USING gin (
        (public.immutable_unaccent(COALESCE(LOWER(search_blob->>'venue_name'), ''))) extensions.gin_trgm_ops
    );
