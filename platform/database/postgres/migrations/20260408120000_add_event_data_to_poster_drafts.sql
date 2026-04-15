-- Phase 0 of "Remove enrichment pipeline":
-- Store the in-progress event JSON directly on the draft so the new
-- "Create draft" form (and CLI ingest) can autosave a single PATCH.
-- Additive only; existing draft rows are unaffected.

ALTER TABLE poster_drafts
    ADD COLUMN IF NOT EXISTS event_data JSONB;

COMMENT ON COLUMN poster_drafts.event_data IS
    'In-progress event JSON (EventDraftData shape) for new publish path';
