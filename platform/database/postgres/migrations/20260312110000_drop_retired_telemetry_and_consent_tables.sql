-- Retire the self-rolled telemetry/GA stack and the now-unused consent audit path.
-- Historical create migrations remain in place for checksum compatibility; this
-- forward migration removes the tables from the supported schema.

DROP TABLE IF EXISTS telemetry_rollup_top_queries_daily CASCADE;
DROP TABLE IF EXISTS telemetry_rollup_top_posters_weekly CASCADE;
DROP TABLE IF EXISTS telemetry_rollup_daily CASCADE;
DROP TABLE IF EXISTS telemetry_sync_state CASCADE;
DROP TABLE IF EXISTS ga_daily_acquisition CASCADE;
DROP TABLE IF EXISTS ga_daily_geo_device CASCADE;
DROP TABLE IF EXISTS search_telemetry CASCADE;
DROP TABLE IF EXISTS consent_records CASCADE;

COMMENT ON TABLE finance_openrouter_usage_daily IS 'Daily OpenRouter usage rollups for admin reporting';
