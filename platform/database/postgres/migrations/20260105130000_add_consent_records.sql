-- ----------------------------------------------------------------------------
-- CONSENT_RECORDS: Consent audit trail
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS consent_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ DEFAULT now(),
    token_hash TEXT NOT NULL UNIQUE,
    consent_version INTEGER NOT NULL,
    essential BOOLEAN NOT NULL DEFAULT true,
    analytics_level TEXT NOT NULL CHECK (analytics_level IN ('minimal', 'full', 'none')),
    location_enabled BOOLEAN NOT NULL DEFAULT false,
    user_id UUID,
    ip_region TEXT,
    user_agent TEXT
);

COMMENT ON TABLE consent_records IS 'Consent audit trail for compliance (admin-only)';

CREATE INDEX IF NOT EXISTS idx_consent_records_created_at ON consent_records(created_at);
CREATE INDEX IF NOT EXISTS idx_consent_records_user_id ON consent_records(user_id);

ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY;

-- Consent records: admin-only (no public policies; service_role bypasses RLS)
