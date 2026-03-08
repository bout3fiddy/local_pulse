-- Structured dedupe candidate search indexes (MAK-224)
-- Keep schema additive and reversible-safe.

CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS "pg_trgm" SCHEMA extensions;

CREATE INDEX IF NOT EXISTS idx_events_event_datetime
    ON events (event_datetime);

CREATE INDEX IF NOT EXISTS idx_events_event_page_url_lower
    ON events ((LOWER(event_page_url)))
    WHERE event_page_url IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_events_title_unaccent_trgm
    ON events
    USING gin (
        (public.immutable_unaccent(COALESCE(LOWER(title), ''))) extensions.gin_trgm_ops
    );

CREATE INDEX IF NOT EXISTS idx_events_location_unaccent_trgm
    ON events
    USING gin (
        (public.immutable_unaccent(COALESCE(LOWER(location), ''))) extensions.gin_trgm_ops
    );

CREATE INDEX IF NOT EXISTS idx_posters_ticketing_url_lower
    ON posters ((LOWER(ticketing_url)))
    WHERE ticketing_url IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_posters_location_hint_unaccent_trgm
    ON posters
    USING gin (
        (public.immutable_unaccent(COALESCE(LOWER(location_hint), ''))) extensions.gin_trgm_ops
    );

CREATE INDEX IF NOT EXISTS idx_posters_user_provided_urls_gin
    ON posters
    USING gin (user_provided_urls);
