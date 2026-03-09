-- Remove legacy embedding columns now that structured metadata dedupe
-- replaces model-service vector matching in ingestion.
ALTER TABLE posters
    DROP COLUMN IF EXISTS sscd_embedding,
    DROP COLUMN IF EXISTS embedding_mobilenet,
    DROP COLUMN IF EXISTS embedding_model,
    DROP COLUMN IF EXISTS embedding_extracted_at;
