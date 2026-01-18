-- ============================================================================
-- ADVANCED ANALYTICS ROLLUPS (ADMIN-ONLY)
-- ============================================================================

-- Session rollups (daily)
CREATE TABLE IF NOT EXISTS analytics_session_rollup_daily (
    day DATE PRIMARY KEY,
    sessions INTEGER NOT NULL DEFAULT 0,
    avg_session_length_sec NUMERIC NOT NULL DEFAULT 0,
    p50_session_length_sec NUMERIC NOT NULL DEFAULT 0,
    actions_per_session NUMERIC NOT NULL DEFAULT 0,
    searches_per_session NUMERIC NOT NULL DEFAULT 0,
    views_per_session NUMERIC NOT NULL DEFAULT 0,
    view_to_like_rate NUMERIC NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE analytics_session_rollup_daily IS 'Daily session rollups for admin analytics (UTC day)';

-- Per-user per-day rollups (retained 90d via job purge)
CREATE TABLE IF NOT EXISTS analytics_user_day (
    day DATE NOT NULL,
    anon_id TEXT NOT NULL,
    searches INTEGER NOT NULL DEFAULT 0,
    views INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    zero_result_searches INTEGER NOT NULL DEFAULT 0,
    errors INTEGER NOT NULL DEFAULT 0,
    first_seen_day DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, anon_id)
);

COMMENT ON TABLE analytics_user_day IS 'Per-user daily activity rollups for retention analysis (admin-only)';

CREATE INDEX IF NOT EXISTS idx_analytics_user_day_day
    ON analytics_user_day (day);

-- Churn breakdown (daily)
CREATE TABLE IF NOT EXISTS analytics_churn_breakdown_daily (
    day DATE NOT NULL,
    churn_window_days INTEGER NOT NULL,
    last_event_name TEXT NOT NULL,
    last_route TEXT NOT NULL DEFAULT '',
    count_users INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, churn_window_days, last_event_name, last_route)
);

COMMENT ON TABLE analytics_churn_breakdown_daily IS 'Daily churn breakdown by last event and route (admin-only)';

CREATE INDEX IF NOT EXISTS idx_analytics_churn_breakdown_day
    ON analytics_churn_breakdown_daily (day);

-- Search quality rollups (daily)
CREATE TABLE IF NOT EXISTS analytics_search_quality_daily (
    day DATE PRIMARY KEY,
    total_searches INTEGER NOT NULL DEFAULT 0,
    zero_result_rate NUMERIC NOT NULL DEFAULT 0,
    error_rate NUMERIC NOT NULL DEFAULT 0,
    search_to_view_conversion NUMERIC NOT NULL DEFAULT 0,
    search_repeats_rate NUMERIC NOT NULL DEFAULT 0,
    time_to_first_view_p50 NUMERIC NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE analytics_search_quality_daily IS 'Daily search quality metrics (admin-only)';

-- Search satisfaction rollups (daily)
CREATE TABLE IF NOT EXISTS analytics_search_satisfaction_daily (
    day DATE PRIMARY KEY,
    searches_count INTEGER NOT NULL DEFAULT 0,
    views_within_10m INTEGER NOT NULL DEFAULT 0,
    likes_within_10m INTEGER NOT NULL DEFAULT 0,
    satisfaction_score NUMERIC NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE analytics_search_satisfaction_daily IS 'Daily search satisfaction score (admin-only)';

-- Content performance rollups (daily)
CREATE TABLE IF NOT EXISTS analytics_content_daily (
    day DATE NOT NULL,
    poster_id TEXT NOT NULL,
    views INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    view_to_like_rate NUMERIC NOT NULL DEFAULT 0,
    unique_viewers INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, poster_id)
);

COMMENT ON TABLE analytics_content_daily IS 'Daily content performance rollups (admin-only)';

CREATE INDEX IF NOT EXISTS idx_analytics_content_daily_day
    ON analytics_content_daily (day);

-- RLS: keep rollups admin-only by default
ALTER TABLE analytics_session_rollup_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics_user_day ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics_churn_breakdown_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics_search_quality_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics_search_satisfaction_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics_content_daily ENABLE ROW LEVEL SECURITY;
