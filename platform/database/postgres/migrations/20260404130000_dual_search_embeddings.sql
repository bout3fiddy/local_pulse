-- ============================================================================
-- DUAL SEARCH EMBEDDINGS: identity + context
-- ============================================================================
--
-- Adds a compact identity embedding from event_type + genre_tags + title.
-- Short queries like "food" score higher against this short embedding
-- than against the full context embedding (query-document length match).
--

ALTER TABLE posters
    ADD COLUMN IF NOT EXISTS search_embedding_identity vector(384);

CREATE INDEX IF NOT EXISTS idx_posters_search_embedding_identity
    ON posters USING hnsw (search_embedding_identity vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);
