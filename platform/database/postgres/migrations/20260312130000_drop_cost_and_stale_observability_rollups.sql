-- Retire DB-backed cost persistence and stale admin rollups.
-- Historical create migrations remain for checksum compatibility; this
-- forward migration removes the tables from the supported schema.

DROP TABLE IF EXISTS api_call_metrics CASCADE;
DROP TABLE IF EXISTS poster_costs CASCADE;
DROP TABLE IF EXISTS ops_sentry_project_stats_daily CASCADE;
DROP TABLE IF EXISTS ops_sentry_top_issues_daily CASCADE;
DROP TABLE IF EXISTS finance_costs_daily CASCADE;
DROP TABLE IF EXISTS finance_gcp_costs_daily CASCADE;
DROP TABLE IF EXISTS finance_openrouter_usage_daily CASCADE;
