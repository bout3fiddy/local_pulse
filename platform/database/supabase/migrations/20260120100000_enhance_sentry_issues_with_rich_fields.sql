-- ============================================================================
-- ENHANCE SENTRY TOP ISSUES WITH RICH FIELDS
-- ============================================================================
-- Adds additional fields from the Sentry API to enable:
-- 1. Click-to-navigate (permalink)
-- 2. Severity filtering (level)
-- 3. Better context (culprit, platform, user_count)
-- ============================================================================

-- Add new columns to ops_sentry_top_issues_daily
ALTER TABLE ops_sentry_top_issues_daily
    ADD COLUMN IF NOT EXISTS permalink TEXT,
    ADD COLUMN IF NOT EXISTS short_id TEXT,
    ADD COLUMN IF NOT EXISTS level TEXT,
    ADD COLUMN IF NOT EXISTS culprit TEXT,
    ADD COLUMN IF NOT EXISTS platform TEXT,
    ADD COLUMN IF NOT EXISTS user_count INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS type TEXT;

COMMENT ON COLUMN ops_sentry_top_issues_daily.permalink IS 'Direct URL to issue in Sentry UI';
COMMENT ON COLUMN ops_sentry_top_issues_daily.short_id IS 'Human-readable issue ID (e.g., PROJECT-123)';
COMMENT ON COLUMN ops_sentry_top_issues_daily.level IS 'Severity level: fatal, error, warning, info';
COMMENT ON COLUMN ops_sentry_top_issues_daily.culprit IS 'Function or location that caused the error';
COMMENT ON COLUMN ops_sentry_top_issues_daily.platform IS 'Platform/language: python, javascript, etc.';
COMMENT ON COLUMN ops_sentry_top_issues_daily.user_count IS 'Number of unique users affected by this issue';
COMMENT ON COLUMN ops_sentry_top_issues_daily.type IS 'Issue type: error, csp, etc.';

-- Index for level filtering (useful for severity-based queries)
CREATE INDEX IF NOT EXISTS idx_ops_sentry_top_issues_level
    ON ops_sentry_top_issues_daily (level);
