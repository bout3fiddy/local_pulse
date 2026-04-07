-- Phase 0 of "Remove enrichment pipeline":
-- Add the columns the new PublishService writes to.
-- All additive; existing rows get safe defaults; legacy reads continue to work.

ALTER TABLE events
    ADD COLUMN IF NOT EXISTS tags TEXT[] DEFAULT '{}'::text[],
    ADD COLUMN IF NOT EXISTS event_datetime_ranges JSONB,
    ADD COLUMN IF NOT EXISTS is_safe BOOLEAN DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS rejection_reason TEXT,
    ADD COLUMN IF NOT EXISTS rejection_details TEXT;

COMMENT ON COLUMN events.tags IS
    'Free-entry user tags (lowercase, deduped). Replaces genre_tags + vibe_tags + type_tags.';
COMMENT ON COLUMN events.event_datetime_ranges IS
    'Authoritative array of (start, stop) pairs for the event. event_datetime/event_datetimes are derived.';
COMMENT ON COLUMN events.is_safe IS
    'Safety verdict from PublishService (text moderation + NSFW image check).';

-- Backfill: for events that already have genre_tags/vibe_tags from the
-- copywriter pipeline, populate the new tags column so the frontend tag
-- fallback can be removed once we drop the old columns.
UPDATE events
SET tags = (
    SELECT COALESCE(array_agg(DISTINCT lower(trim(tag))) FILTER (WHERE tag IS NOT NULL AND trim(tag) <> ''), '{}'::text[])
    FROM unnest(
        array_cat(
            COALESCE(genre_tags, '{}'::text[]),
            COALESCE(vibe_tags, '{}'::text[])
        )
    ) AS tag
)
WHERE (tags IS NULL OR tags = '{}'::text[])
  AND (
        (genre_tags IS NOT NULL AND cardinality(genre_tags) > 0)
     OR (vibe_tags  IS NOT NULL AND cardinality(vibe_tags)  > 0)
  );

CREATE INDEX IF NOT EXISTS idx_events_tags_gin ON events USING gin (tags);
