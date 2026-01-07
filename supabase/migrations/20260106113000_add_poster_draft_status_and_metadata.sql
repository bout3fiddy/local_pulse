-- Add status, error_message, and metadata columns to poster_drafts for background processing
-- Safe, additive migration per project rules

ALTER TABLE poster_drafts
    ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'uploading'
        CHECK (status IN ('uploading', 'processing', 'ready', 'failed')),
    ADD COLUMN IF NOT EXISTS error_message TEXT,
    ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE INDEX IF NOT EXISTS idx_poster_drafts_status_updated_at
    ON poster_drafts (status, updated_at DESC);
