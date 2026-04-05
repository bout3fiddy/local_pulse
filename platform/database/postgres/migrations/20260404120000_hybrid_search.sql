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
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
AS $$
    -- Pure SQL: no PL/pgSQL SPI, so IMMUTABLE is provably correct.
    SELECT
        setweight(to_tsvector('simple', public.immutable_unaccent(
            COALESCE(blob->>'title', '') || ' ' ||
            COALESCE(blob->>'venue_name', '') || ' ' ||
            COALESCE(blob->>'venue_city', '')
        )), 'A') ||
        setweight(to_tsvector('simple', public.immutable_unaccent(
            COALESCE((
                SELECT string_agg(elem, ' ')
                FROM jsonb_array_elements_text(
                    CASE WHEN jsonb_typeof(blob->'artists') = 'array'
                         THEN blob->'artists' ELSE '[]'::jsonb END
                ) AS elem
            ), '')
        )), 'B') ||
        setweight(to_tsvector('simple', public.immutable_unaccent(
            COALESCE((
                SELECT string_agg(elem, ' ')
                FROM jsonb_array_elements_text(
                    CASE WHEN jsonb_typeof(blob->'genre_tags') = 'array'
                         THEN blob->'genre_tags' ELSE '[]'::jsonb END
                ) AS elem
            ), '') || ' ' || COALESCE(blob->>'date', '')
        )), 'C') ||
        setweight(to_tsvector('simple', public.immutable_unaccent(
            COALESCE(blob->>'full_text', '')
        )), 'D')
$$;

-- 1c. Replace the tsvector column with the weighted version.
-- Use a plain column + trigger instead of GENERATED ALWAYS STORED to avoid
-- an ACCESS EXCLUSIVE table rewrite on the posters table.
DROP INDEX IF EXISTS idx_posters_search_tsv_simple_unaccent;
ALTER TABLE posters DROP COLUMN IF EXISTS search_tsv_simple_unaccent;

ALTER TABLE posters ADD COLUMN search_tsv_simple_unaccent tsvector;

-- Trigger keeps the tsvector column in sync with search_blob.
CREATE OR REPLACE FUNCTION public.trg_update_search_tsvector()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.search_tsv_simple_unaccent := public.build_search_tsvector(NEW.search_blob);
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS search_tsv_update ON posters;
CREATE TRIGGER search_tsv_update
    BEFORE INSERT OR UPDATE OF search_blob ON posters
    FOR EACH ROW EXECUTE FUNCTION public.trg_update_search_tsvector();

-- Backfill existing rows (row-level locks only, no table rewrite).
UPDATE posters SET search_tsv_simple_unaccent = public.build_search_tsvector(search_blob)
WHERE search_blob IS NOT NULL;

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
