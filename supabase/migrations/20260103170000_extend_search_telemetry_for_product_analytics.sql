-- ============================================================================
-- PRODUCT ANALYTICS TELEMETRY EXTENSION
-- ============================================================================

ALTER TABLE search_telemetry
    ADD COLUMN IF NOT EXISTS event_name TEXT NOT NULL DEFAULT 'search_submitted';

ALTER TABLE search_telemetry
    ADD COLUMN IF NOT EXISTS route TEXT;

ALTER TABLE search_telemetry
    ADD COLUMN IF NOT EXISTS referrer TEXT;

ALTER TABLE search_telemetry
    ADD COLUMN IF NOT EXISTS utm_source TEXT;

ALTER TABLE search_telemetry
    ADD COLUMN IF NOT EXISTS utm_medium TEXT;

ALTER TABLE search_telemetry
    ADD COLUMN IF NOT EXISTS utm_campaign TEXT;

ALTER TABLE search_telemetry
    ADD COLUMN IF NOT EXISTS utm_term TEXT;

ALTER TABLE search_telemetry
    ADD COLUMN IF NOT EXISTS utm_content TEXT;

ALTER TABLE search_telemetry
    ADD COLUMN IF NOT EXISTS event_properties JSONB;

CREATE INDEX IF NOT EXISTS idx_search_telemetry_event_name
    ON search_telemetry (event_name);

COMMENT ON TABLE search_telemetry IS 'Anonymized product telemetry for analytics and audit (admin-only)';
