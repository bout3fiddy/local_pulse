-- ============================================================================
-- RELIABILITY + FINOPS + ACQUISITION ROLLUPS (ADMIN-ONLY)
-- ============================================================================

-- Reliability: Sentry project stats (daily)
CREATE TABLE IF NOT EXISTS ops_sentry_project_stats_daily (
    day DATE NOT NULL,
    project_slug TEXT NOT NULL,
    error_events_count INTEGER NOT NULL DEFAULT 0,
    transaction_events_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, project_slug)
);

COMMENT ON TABLE ops_sentry_project_stats_daily IS 'Daily Sentry project stats for admin reliability dashboards';

CREATE INDEX IF NOT EXISTS idx_ops_sentry_project_stats_day
    ON ops_sentry_project_stats_daily (day);

-- Reliability: Sentry top issues (bounded by ingestion job)
CREATE TABLE IF NOT EXISTS ops_sentry_top_issues_daily (
    day DATE NOT NULL,
    issue_id TEXT NOT NULL,
    project_slug TEXT NOT NULL,
    title TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    first_seen TIMESTAMPTZ,
    last_seen TIMESTAMPTZ,
    is_unresolved BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, issue_id)
);

COMMENT ON TABLE ops_sentry_top_issues_daily IS 'Daily top Sentry issues (admin-only, bounded)';

CREATE INDEX IF NOT EXISTS idx_ops_sentry_top_issues_day
    ON ops_sentry_top_issues_daily (day);

CREATE INDEX IF NOT EXISTS idx_ops_sentry_top_issues_project_day
    ON ops_sentry_top_issues_daily (project_slug, day);

-- FinOps: unified daily costs
CREATE TABLE IF NOT EXISTS finance_costs_daily (
    day DATE NOT NULL,
    vendor TEXT NOT NULL,
    service TEXT NOT NULL,
    cost_usd NUMERIC NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'USD',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, vendor, service)
);

COMMENT ON TABLE finance_costs_daily IS 'Unified daily costs by vendor/service (admin-only)';

CREATE INDEX IF NOT EXISTS idx_finance_costs_daily_day
    ON finance_costs_daily (day);

-- FinOps: GCP billing rollups (daily)
CREATE TABLE IF NOT EXISTS finance_gcp_costs_daily (
    day DATE NOT NULL,
    gcp_service TEXT NOT NULL,
    sku TEXT NOT NULL,
    project_id TEXT NOT NULL,
    cost_usd NUMERIC NOT NULL DEFAULT 0,
    credits_usd NUMERIC NOT NULL DEFAULT 0,
    labels JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, gcp_service, sku, project_id)
);

COMMENT ON TABLE finance_gcp_costs_daily IS 'Daily GCP billing rollups from BigQuery export (admin-only)';

CREATE INDEX IF NOT EXISTS idx_finance_gcp_costs_daily_day
    ON finance_gcp_costs_daily (day);

CREATE INDEX IF NOT EXISTS idx_finance_gcp_costs_daily_project
    ON finance_gcp_costs_daily (project_id);

-- FinOps: OpenRouter usage rollups (daily)
CREATE TABLE IF NOT EXISTS finance_openrouter_usage_daily (
    day DATE NOT NULL,
    model TEXT NOT NULL,
    requests INTEGER NOT NULL DEFAULT 0,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd NUMERIC NOT NULL DEFAULT 0,
    cache_hit_rate NUMERIC NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, model)
);

COMMENT ON TABLE finance_openrouter_usage_daily IS 'Daily OpenRouter usage rollups derived from telemetry (admin-only)';

CREATE INDEX IF NOT EXISTS idx_finance_openrouter_usage_daily_day
    ON finance_openrouter_usage_daily (day);

-- Acquisition: GA4 channel rollups (daily)
CREATE TABLE IF NOT EXISTS ga_daily_acquisition (
    day DATE NOT NULL,
    source TEXT NOT NULL,
    medium TEXT NOT NULL,
    campaign TEXT NOT NULL,
    sessions INTEGER NOT NULL DEFAULT 0,
    active_users INTEGER NOT NULL DEFAULT 0,
    new_users INTEGER NOT NULL DEFAULT 0,
    engaged_sessions INTEGER NOT NULL DEFAULT 0,
    avg_session_duration NUMERIC NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, source, medium, campaign)
);

COMMENT ON TABLE ga_daily_acquisition IS 'Daily GA4 acquisition metrics cached for admin (admin-only)';

CREATE INDEX IF NOT EXISTS idx_ga_daily_acquisition_day
    ON ga_daily_acquisition (day);

-- Acquisition: GA4 geo + device rollups (daily)
CREATE TABLE IF NOT EXISTS ga_daily_geo_device (
    day DATE NOT NULL,
    country TEXT NOT NULL,
    region TEXT NOT NULL,
    device_category TEXT NOT NULL,
    sessions INTEGER NOT NULL DEFAULT 0,
    active_users INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, country, region, device_category)
);

COMMENT ON TABLE ga_daily_geo_device IS 'Daily GA4 geo + device metrics cached for admin (admin-only)';

CREATE INDEX IF NOT EXISTS idx_ga_daily_geo_device_day
    ON ga_daily_geo_device (day);

-- RLS: keep rollups admin-only by default
ALTER TABLE ops_sentry_project_stats_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops_sentry_top_issues_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE finance_costs_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE finance_gcp_costs_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE finance_openrouter_usage_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE ga_daily_acquisition ENABLE ROW LEVEL SECURITY;
ALTER TABLE ga_daily_geo_device ENABLE ROW LEVEL SECURITY;
