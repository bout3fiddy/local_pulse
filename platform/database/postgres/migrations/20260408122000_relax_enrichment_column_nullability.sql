-- Phase 5 of "Remove enrichment pipeline":
-- The legacy enrichment pipeline (vision + copywriter + scrapers + ABSURD)
-- has been deleted. The PublishService writes user-supplied JSON directly
-- and never produces vision/copywriter columns.
--
-- Two responsibilities:
--   1. Resolve any drafts left in the legacy ``processing`` state to
--      ``failed`` so the constraint tightening in Migration 4 cannot fail
--      on them.
--   2. Make every legacy enrichment column NULL-safe in case downstream
--      code (or older readers) still reference them between this migration
--      and the DROP in Migration 4.
--
-- All operations are idempotent and reversible.

-- Resolve mid-flight legacy drafts.
UPDATE poster_drafts
SET status = 'failed',
    error_message = COALESCE(error_message,
        'Resolved during enrichment pipeline retirement (Phase 5).'),
    updated_at = NOW()
WHERE status = 'processing';

-- Make legacy enrichment-managed columns nullable. ALTER COLUMN .. DROP NOT NULL
-- is a no-op when the column is already nullable, so this is safe to re-run.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'events' AND column_name = 'genre_tags' AND is_nullable = 'NO'
    ) THEN
        EXECUTE 'ALTER TABLE events ALTER COLUMN genre_tags DROP NOT NULL';
    END IF;
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'events' AND column_name = 'vibe_tags' AND is_nullable = 'NO'
    ) THEN
        EXECUTE 'ALTER TABLE events ALTER COLUMN vibe_tags DROP NOT NULL';
    END IF;
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'events' AND column_name = 'type_tags' AND is_nullable = 'NO'
    ) THEN
        EXECUTE 'ALTER TABLE events ALTER COLUMN type_tags DROP NOT NULL';
    END IF;
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'events' AND column_name = 'description_paragraphs' AND is_nullable = 'NO'
    ) THEN
        EXECUTE 'ALTER TABLE events ALTER COLUMN description_paragraphs DROP NOT NULL';
    END IF;
END$$;
