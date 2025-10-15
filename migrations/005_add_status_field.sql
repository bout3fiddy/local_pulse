-- Migration 005: Add proper status tracking to posters table
-- Fixes the hacky workaround where status was stored in vision_model field

-- Create status enum type
CREATE TYPE poster_status AS ENUM ('pending_enrichment', 'enriched', 'failed');

-- Add status column to posters table
ALTER TABLE posters 
ADD COLUMN status poster_status DEFAULT 'pending_enrichment';

-- Migrate existing data: if vision_model = 'pending_enrichment', set proper status
UPDATE posters 
SET status = 'pending_enrichment'
WHERE vision_model = 'pending_enrichment';

-- Now update vision_model to a sensible default where it was used as status
UPDATE posters 
SET vision_model = 'moondream'
WHERE vision_model = 'pending_enrichment';

-- Add index for fast queries on status
CREATE INDEX idx_posters_status ON posters(status) WHERE status = 'pending_enrichment';

-- Add index for enrichment worker queries (status + created_at for ordering)
CREATE INDEX idx_posters_pending ON posters(status, processing_date) 
WHERE status = 'pending_enrichment';

-- Add failed_reason column for error tracking
ALTER TABLE posters 
ADD COLUMN failed_reason TEXT;

-- Add enriched_at timestamp to track when enrichment completed
ALTER TABLE posters 
ADD COLUMN enriched_at TIMESTAMPTZ;

-- Comments for documentation
COMMENT ON COLUMN posters.status IS 'Current processing status of the poster';
COMMENT ON COLUMN posters.failed_reason IS 'Error message if enrichment failed';
COMMENT ON COLUMN posters.enriched_at IS 'Timestamp when enrichment completed successfully';

