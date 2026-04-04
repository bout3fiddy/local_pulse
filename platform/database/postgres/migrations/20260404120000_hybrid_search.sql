-- ============================================================================
-- HYBRID SEARCH: Weighted BM25 tsvector + pgvector semantic embeddings
-- ============================================================================
--
-- Goals:
-- 1. Fix FTS to cover ALL structured fields (title, venue, artists, genres)
--    with field-level weighting (title/venue rank higher than description).
-- 2. Add a vector(384) column for multilingual semantic search via pgvector.
-- 3. Drop unused legacy tsvector columns to offset write amplification.
--
-- Weight scheme:
--   A (highest): title, venue_name, venue_city
--   B:           artists
--   C:           genre_tags, date
--   D (lowest):  full_text (description)
--

-- 1a. Enable pgvector extension for semantic search.
CREATE EXTENSION IF NOT EXISTS vector;

-- 1b. Weighted tsvector builder function.
--
-- Builds a single weighted tsvector from individual search_blob JSONB fields.
-- IMMUTABLE because it reads only from its parameter; all internal calls
-- (jsonb_array_elements_text, to_tsvector, immutable_unaccent, setweight)
-- are deterministic.
CREATE OR REPLACE FUNCTION public.build_search_tsvector(blob jsonb)
RETURNS tsvector
LANGUAGE plpgsql
IMMUTABLE
PARALLEL SAFE
AS $$
DECLARE
    weight_a text;
    weight_b text;
    weight_c text;
    weight_d text;
    elem text;
    parts text[];
BEGIN
    -- Weight A: title, venue_name, venue_city
    weight_a := COALESCE(blob->>'title', '') || ' '
             || COALESCE(blob->>'venue_name', '') || ' '
             || COALESCE(blob->>'venue_city', '');

    -- Weight B: artists array -> space-joined
    parts := ARRAY[]::text[];
    IF jsonb_typeof(blob->'artists') = 'array' THEN
        FOR elem IN SELECT jsonb_array_elements_text(blob->'artists')
        LOOP
            parts := array_append(parts, elem);
        END LOOP;
    END IF;
    weight_b := array_to_string(parts, ' ');

    -- Weight C: genre_tags array + human-readable date string
    parts := ARRAY[]::text[];
    IF jsonb_typeof(blob->'genre_tags') = 'array' THEN
        FOR elem IN SELECT jsonb_array_elements_text(blob->'genre_tags')
        LOOP
            parts := array_append(parts, elem);
        END LOOP;
    END IF;
    weight_c := array_to_string(parts, ' ') || ' ' || COALESCE(blob->>'date', '');

    -- Weight D: full_text (description)
    weight_d := COALESCE(blob->>'full_text', '');

    RETURN
        setweight(to_tsvector('simple', public.immutable_unaccent(weight_a)), 'A') ||
        setweight(to_tsvector('simple', public.immutable_unaccent(weight_b)), 'B') ||
        setweight(to_tsvector('simple', public.immutable_unaccent(weight_c)), 'C') ||
        setweight(to_tsvector('simple', public.immutable_unaccent(weight_d)), 'D');
END;
$$;

-- 1c. Replace the generated tsvector column with the weighted version.
-- Same column name avoids query-layer changes; ts_rank_cd automatically
-- factors in A/B/C/D weights.
DROP INDEX IF EXISTS idx_posters_search_tsv_simple_unaccent;
ALTER TABLE posters DROP COLUMN IF EXISTS search_tsv_simple_unaccent;

ALTER TABLE posters
    ADD COLUMN search_tsv_simple_unaccent tsvector GENERATED ALWAYS AS (
        public.build_search_tsvector(search_blob)
    ) STORED;

CREATE INDEX idx_posters_search_tsv_simple_unaccent
    ON posters USING gin(search_tsv_simple_unaccent);

-- 1d. Add vector column for multilingual semantic embeddings.
-- paraphrase-multilingual-MiniLM-L12-v2 produces 384-dimensional vectors.
-- HNSW index for fast approximate nearest-neighbor search.
ALTER TABLE posters
    ADD COLUMN IF NOT EXISTS search_embedding vector(384);

CREATE INDEX IF NOT EXISTS idx_posters_search_embedding
    ON posters USING hnsw (search_embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- 1e. Drop unused legacy tsvector columns and their indexes.
-- search_tsv (english config) and search_tsv_simple (simple, no unaccent)
-- are not referenced by any query code.
DROP INDEX IF EXISTS idx_posters_search_tsv;
ALTER TABLE posters DROP COLUMN IF EXISTS search_tsv;

DROP INDEX IF EXISTS idx_posters_search_tsv_simple;
ALTER TABLE posters DROP COLUMN IF EXISTS search_tsv_simple;
