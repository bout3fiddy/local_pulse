-- ============================================================================
-- SEARCH TELEMETRY
-- ============================================================================

-- ---------------------------------------------------------------------------
-- SEARCH_TELEMETRY: anonymized search analytics (admin-only access)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS search_telemetry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ DEFAULT now(),
    user_id UUID,
    anon_id TEXT,
    query TEXT NOT NULL,
    results_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('success', 'error')),
    error_message TEXT,
    timezone TEXT,
    device_type TEXT,
    browser TEXT,
    language TEXT,
    location JSONB,
    ip_region TEXT
);

COMMENT ON TABLE search_telemetry IS 'Anonymized search telemetry for analytics and audit (admin-only)';

CREATE INDEX IF NOT EXISTS idx_search_telemetry_created_at ON search_telemetry (created_at);
CREATE INDEX IF NOT EXISTS idx_search_telemetry_user_id ON search_telemetry (user_id);
CREATE INDEX IF NOT EXISTS idx_search_telemetry_anon_id ON search_telemetry (anon_id);

ALTER TABLE search_telemetry ENABLE ROW LEVEL SECURITY;
