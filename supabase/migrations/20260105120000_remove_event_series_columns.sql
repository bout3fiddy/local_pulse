-- Remove series grouping from events and update poster region defaults.

ALTER TABLE posters
    ALTER COLUMN region SET DEFAULT 'unknown';

ALTER TABLE events
    DROP COLUMN IF EXISTS series_id,
    DROP COLUMN IF EXISTS series_name,
    DROP COLUMN IF EXISTS is_series_instance;

DROP INDEX IF EXISTS idx_events_series_id;
