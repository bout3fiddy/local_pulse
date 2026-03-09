-- ============================================================================
-- ANALYTICS ROLLUPS (ADMIN-ONLY)
-- ============================================================================

-- Daily rollups for engagement + core metrics
CREATE TABLE IF NOT EXISTS telemetry_rollup_daily (
    day DATE PRIMARY KEY,
    active_users INTEGER NOT NULL DEFAULT 0,
    searches INTEGER NOT NULL DEFAULT 0,
    views INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    uploads_completed INTEGER NOT NULL DEFAULT 0,
    auth_completed INTEGER NOT NULL DEFAULT 0,
    zero_result_searches INTEGER NOT NULL DEFAULT 0,
    total_searches INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE telemetry_rollup_daily IS 'Daily telemetry rollups for admin analytics (UTC day)';

-- Top queries per day (bounded by exporter job)
CREATE TABLE IF NOT EXISTS telemetry_rollup_top_queries_daily (
    day DATE NOT NULL,
    query TEXT NOT NULL,
    search_count INTEGER NOT NULL DEFAULT 0,
    unique_searchers INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (day, query)
);

COMMENT ON TABLE telemetry_rollup_top_queries_daily IS 'Top search queries per day (admin-only)';

CREATE INDEX IF NOT EXISTS idx_rollup_top_queries_day
    ON telemetry_rollup_top_queries_daily (day);

-- Top posters per week (bounded by exporter job)
CREATE TABLE IF NOT EXISTS telemetry_rollup_top_posters_weekly (
    week_start DATE NOT NULL,
    poster_id TEXT NOT NULL,
    views INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    unique_viewers INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (week_start, poster_id)
);

COMMENT ON TABLE telemetry_rollup_top_posters_weekly IS 'Weekly top posters (views/likes) for admin analytics';

CREATE INDEX IF NOT EXISTS idx_rollup_top_posters_week
    ON telemetry_rollup_top_posters_weekly (week_start);

-- RLS: keep rollups admin-only by default
ALTER TABLE telemetry_rollup_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE telemetry_rollup_top_queries_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE telemetry_rollup_top_posters_weekly ENABLE ROW LEVEL SECURITY;
