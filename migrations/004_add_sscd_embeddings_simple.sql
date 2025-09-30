-- Add SSCD embeddings support for poster deduplication
-- Simplified version without pgvector (uses FLOAT[] for now)

-- Add embedding column as array of floats (2048 dimensions)
ALTER TABLE posters 
ADD COLUMN IF NOT EXISTS sscd_embedding FLOAT[];

-- Add metadata columns for embedding tracking
ALTER TABLE posters
ADD COLUMN IF NOT EXISTS embedding_model TEXT DEFAULT 'resnet50';

ALTER TABLE posters
ADD COLUMN IF NOT EXISTS embedding_extracted_at TIMESTAMPTZ;

-- Create GIN index for array operations (not optimal but works without pgvector)
CREATE INDEX IF NOT EXISTS idx_posters_embedding_exists 
ON posters (embedding_model) 
WHERE sscd_embedding IS NOT NULL;

-- Update existing rows
UPDATE posters 
SET embedding_model = 'pending'
WHERE sscd_embedding IS NULL AND embedding_model IS NULL;
