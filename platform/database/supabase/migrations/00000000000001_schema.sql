-- ============================================================================
-- LOCAL PULSE DATABASE SCHEMA
-- ============================================================================
-- This is the COMPLETE database schema for Local Pulse.
-- Run this file to set up a fresh database.
--
-- See DATABASE.md for full documentation.
--
-- Last updated: 2026-01-05
-- ============================================================================

-- ============================================================================
-- EXTENSIONS
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";                    -- UUID generation
CREATE EXTENSION IF NOT EXISTS "vector" SCHEMA extensions;     -- Vector embeddings (in extensions schema per Supabase best practice)

-- ============================================================================
-- CORE TABLES
-- ============================================================================

-- ----------------------------------------------------------------------------
-- POSTERS: Main table for uploaded event posters
-- Written by: ingestion, enrichment, model_service
-- Read by: all services
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS posters (
    -- Primary key
    poster_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Image data
    file_path TEXT NOT NULL,                              -- Path in storage bucket
    text_hash VARCHAR(64) NOT NULL UNIQUE,                -- Hash of extracted text (deduplication)

    -- Processing status
    status TEXT DEFAULT 'pending_enrichment',             -- pending_enrichment → enriched → compiled
    vision_status TEXT DEFAULT 'pending_vision',          -- pending_vision → completed
    failed_reason TEXT,                                   -- Error message if processing failed

    -- OCR results
    extracted_text TEXT,                                  -- Raw text from poster
    poster_text TEXT,                                     -- Cleaned text
    word_count INTEGER,
    ocr_confidence NUMERIC,
    ocr_processing_time INTERVAL,
    ocr_strategy TEXT,

    -- Vision AI analysis
    vision_model TEXT,                                    -- Model used (e.g., gpt-4-vision)
    overall_theme TEXT,
    visual_style TEXT,
    target_audience TEXT,
    atmosphere TEXT,
    notable_clues TEXT[],
    atmosphere_tags TEXT[],
    audience_tags TEXT[],

    -- External data
    website_url TEXT,
    website_source TEXT,
    website_content TEXT DEFAULT '',
    user_provided_url TEXT,
    user_provided_urls TEXT[],
    location_hint TEXT,
    extra_context TEXT,
    ticketing_url TEXT,
    region VARCHAR(10) DEFAULT 'unknown',

    -- Enrichment results
    enrichment_providers TEXT[],
    context_doc TEXT,
    venue_data JSONB,
    cost_summary JSONB,

    -- Compiled output
    compiled_pulse_script TEXT,                           -- Final markdown summary
    compiled_at TIMESTAMP,
    search_blob JSONB,                                    -- Searchable metadata for landing page
    search_tsv tsvector GENERATED ALWAYS AS (
        to_tsvector('english', COALESCE(search_blob->>'full_text', ''))
    ) STORED,                                              -- Full-text search vector for search_blob.full_text

    -- ML embeddings
    sscd_embedding vector(2048),
    embedding_mobilenet vector(960),                      -- MobileNetV3 for visual similarity
    embedding_model TEXT,
    embedding_extracted_at TIMESTAMPTZ,
    perceptual_hash TEXT,

    -- Ownership
    owner_id UUID,
    uploaded_by VARCHAR(255),                             -- Email of uploader
    last_edited_by VARCHAR(255),
    last_edited_at TIMESTAMP,

    -- Timestamps
    processing_date TIMESTAMPTZ,
    total_processing_time INTERVAL,
    enriched_at TIMESTAMPTZ,
    vision_completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

COMMENT ON TABLE posters IS 'Main table storing uploaded event posters and their metadata';
COMMENT ON COLUMN posters.uploaded_by IS 'Email of user who uploaded this poster';
COMMENT ON COLUMN posters.search_blob IS 'Searchable metadata extracted from compiled_pulse_script for landing page queries';
COMMENT ON COLUMN posters.search_tsv IS 'Full-text search vector for search_blob.full_text';
COMMENT ON COLUMN posters.embedding_mobilenet IS 'MobileNetV3 Large embedding (960-dim) for visual similarity search';

-- ----------------------------------------------------------------------------
-- EVENTS: Event data extracted from posters
-- Written by: enrichment
-- Read by: frontend
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS events (
    -- Primary key
    event_id SERIAL PRIMARY KEY,
    poster_id UUID REFERENCES posters(poster_id) ON DELETE CASCADE,

    -- Basic info
    title TEXT NOT NULL,
    description TEXT,
    location TEXT,
    performers TEXT[],
    schedule TEXT[],

    -- Date/time
    event_datetime TIMESTAMPTZ,                           -- Primary event date/time
    event_datetimes TIMESTAMPTZ[],                        -- Multiple dates (recurring events)
    event_end_datetime TIMESTAMPTZ,
    door_time TIME,

    -- Pricing
    pricing JSONB,
    event_page_url TEXT,
    age_restriction VARCHAR(20),

    -- Event type flags
    is_recurring BOOLEAN DEFAULT false,
    recurrence_pattern TEXT,
    is_multi_day BOOLEAN DEFAULT false,
    multi_day_type TEXT CHECK (multi_day_type IN ('festival', 'exhibition', 'conference', 'workshop_series', 'residency', 'other')),

    -- Status
    status TEXT DEFAULT 'scheduled',
    is_cancelled BOOLEAN DEFAULT false,
    is_sold_out BOOLEAN DEFAULT false,
    is_postponed BOOLEAN DEFAULT false,

    -- Audit
    last_edited_by VARCHAR(255),
    last_edited_at TIMESTAMP,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

COMMENT ON TABLE events IS 'Events extracted from posters';

-- ----------------------------------------------------------------------------
-- ENTITIES: Artists, venues, promoters extracted from posters
-- Written by: enrichment
-- Read by: frontend
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS entities (
    -- Primary key
    entity_id SERIAL PRIMARY KEY,
    poster_id UUID REFERENCES posters(poster_id) ON DELETE CASCADE,

    -- Basic info
    name TEXT NOT NULL,
    entity_type TEXT,                                     -- performer, venue, promoter, dj, etc.
    confidence NUMERIC DEFAULT 0.5,
    insights TEXT,
    is_musical BOOLEAN DEFAULT false,
    description TEXT,
    search_query TEXT,
    event_role TEXT,                                      -- headliner, support, resident, etc.

    -- External data (from enrichment APIs)
    social_media JSONB DEFAULT '{}',
    google_places JSONB DEFAULT '{}',                     -- Venue location data
    spotify JSONB DEFAULT '{}',                           -- Artist Spotify data
    google_kg JSONB DEFAULT '{}',                         -- Knowledge Graph data
    tavily JSONB DEFAULT '{}',                            -- Web search data
    google_cse JSONB DEFAULT '{}',                        -- Custom search data
    enrichment_queries JSONB DEFAULT '{}',
    consolidation_flags JSONB DEFAULT '{}',

    -- Audit
    enriched_at TIMESTAMPTZ,
    enrichment_version TEXT,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now(),

    -- Unique constraint: one entity per name/type per poster
    UNIQUE(poster_id, name, entity_type)
);

COMMENT ON TABLE entities IS 'Performers, venues, and other entities mentioned in posters';

-- ----------------------------------------------------------------------------
-- VISION_ANALYSIS: AI vision analysis results
-- Written by: enrichment (pre_enrichment.py)
-- Read by: enrichment, frontend
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS vision_analysis (
    -- Primary key (one-to-one with posters)
    poster_id UUID PRIMARY KEY REFERENCES posters(poster_id) ON DELETE CASCADE,

    -- Model info
    vision_model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,

    -- Results
    vision_result JSONB NOT NULL,                         -- Raw AI response
    vision_context JSONB,                                 -- Structured extracted data
    extracted_events JSONB,                               -- Events found by vision
    extracted_entities JSONB,                             -- Entities found by vision
    context_document TEXT,                                -- Assembled context for LLM
    event_type TEXT,                                      -- Event category

    -- Text extraction
    poster_text TEXT,
    text_hash VARCHAR(64),

    -- Content moderation
    is_safe BOOLEAN DEFAULT true,
    rejection_reason TEXT,
    rejection_details TEXT,

    -- Audit
    processing_time FLOAT,                                -- Seconds
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

COMMENT ON TABLE vision_analysis IS 'AI vision analysis results for posters';
COMMENT ON COLUMN vision_analysis.extracted_events IS 'Events extracted by vision model during pre-enrichment (JSON array)';
COMMENT ON COLUMN vision_analysis.context_document IS 'Assembled context document for LLM compilation (markdown format)';
COMMENT ON COLUMN vision_analysis.processing_time IS 'Time in seconds for vision analysis processing';
COMMENT ON COLUMN vision_analysis.event_type IS 'Event type extracted by vision model (e.g., concert, exhibition, workshop)';

-- ============================================================================
-- USER TABLES
-- ============================================================================

-- ----------------------------------------------------------------------------
-- USER_PROFILES: User account data
-- Written by: frontend
-- Read by: frontend
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_profiles (
    id UUID PRIMARY KEY,                                  -- Matches auth.users.id
    email TEXT,
    display_name TEXT,
    avatar_url TEXT,
    onboarding_prompted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

COMMENT ON TABLE user_profiles IS 'User profile data linked to Supabase Auth';

-- ----------------------------------------------------------------------------
-- POSTER_DRAFTS: User upload drafts
-- Written by: frontend
-- Read by: frontend
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS poster_drafts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_email VARCHAR(255) NOT NULL,
    image_storage_path TEXT,
    urls JSONB DEFAULT '[]',
    ticket_url TEXT,
    location_hint TEXT,
    extra_context TEXT,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- ----------------------------------------------------------------------------
-- EVENT_LIKES: User saved events
-- Written by: frontend
-- Read by: frontend
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS event_likes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    poster_id UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE(user_id, poster_id)
);

COMMENT ON TABLE event_likes IS 'User likes/saves on events';

-- ============================================================================
-- OPERATIONAL TABLES
-- ============================================================================

-- ----------------------------------------------------------------------------
-- API_CALL_METRICS: Track API usage and costs
-- Written by: enrichment
-- Read by: (analytics)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS api_call_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    run_id UUID NOT NULL,
    stage TEXT NOT NULL,                                  -- vision, enrichment, compilation
    provider TEXT NOT NULL,                               -- openai, google, spotify, etc.
    model TEXT,
    operation TEXT,
    tokens_input INTEGER DEFAULT 0,
    tokens_output INTEGER DEFAULT 0,
    queries_count INTEGER DEFAULT 0,
    cost_usd NUMERIC DEFAULT 0.0 NOT NULL,
    metadata JSONB DEFAULT '{}',
    duration_ms NUMERIC DEFAULT 0.0,
    success BOOLEAN DEFAULT true,
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

COMMENT ON TABLE api_call_metrics IS 'Detailed metrics for each API call during enrichment';

-- ----------------------------------------------------------------------------
-- POSTER_COSTS: Aggregated costs per poster
-- Written by: enrichment
-- Read by: (analytics)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS poster_costs (
    poster_id UUID PRIMARY KEY REFERENCES posters(poster_id) ON DELETE CASCADE,
    total_cost_usd NUMERIC DEFAULT 0.0 NOT NULL,
    llm_cost_usd NUMERIC DEFAULT 0.0 NOT NULL,
    cse_cost_usd NUMERIC DEFAULT 0.0 NOT NULL,
    places_cost_usd NUMERIC DEFAULT 0.0 NOT NULL,
    firecrawl_cost_usd NUMERIC DEFAULT 0.0 NOT NULL,
    spotify_cost_usd NUMERIC DEFAULT 0.0 NOT NULL,
    other_costs_usd NUMERIC DEFAULT 0.0 NOT NULL,
    tokens_input_total INTEGER DEFAULT 0,
    tokens_output_total INTEGER DEFAULT 0,
    llm_calls_count INTEGER DEFAULT 0,
    cse_calls_count INTEGER DEFAULT 0,
    places_calls_count INTEGER DEFAULT 0,
    firecrawl_calls_count INTEGER DEFAULT 0,
    spotify_calls_count INTEGER DEFAULT 0,
    other_calls_count INTEGER DEFAULT 0,
    last_run_id UUID,
    last_updated TIMESTAMPTZ DEFAULT now()
);

COMMENT ON TABLE poster_costs IS 'Aggregated costs per poster for cost tracking';

-- ----------------------------------------------------------------------------
-- SEARCH_TELEMETRY: Anonymized product analytics
-- Written by: frontend (via backend)
-- Read by: (admin only)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS search_telemetry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ DEFAULT now(),
    event_name TEXT NOT NULL DEFAULT 'search_submitted',
    route TEXT,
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
    ip_region TEXT,
    referrer TEXT,
    utm_source TEXT,
    utm_medium TEXT,
    utm_campaign TEXT,
    utm_term TEXT,
    utm_content TEXT,
    event_properties JSONB
);

COMMENT ON TABLE search_telemetry IS 'Anonymized product telemetry for analytics and audit (admin-only)';

-- ----------------------------------------------------------------------------
-- CONSENT_RECORDS: Consent audit trail
-- Written by: frontend (via backend)
-- Read by: (admin only)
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

-- ----------------------------------------------------------------------------
-- ANALYTICS ROLLUPS: Reliability + FinOps + Acquisition (admin-only)
-- Written by: admin analytics
-- Read by: admin analytics
-- ----------------------------------------------------------------------------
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

-- ----------------------------------------------------------------------------
-- ENTITY_CACHE: Cache enrichment lookups
-- Written by: enrichment
-- Read by: enrichment
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS entity_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    normalized_name TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    region TEXT DEFAULT 'NL' NOT NULL,
    data JSONB NOT NULL,
    hit_count INTEGER DEFAULT 0,
    enrichment_version TEXT,
    created_at TIMESTAMPTZ DEFAULT now(),
    last_enriched_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE(normalized_name, entity_type, region)
);

COMMENT ON TABLE entity_cache IS 'Cached enrichment data to avoid re-fetching for known entities';

-- ----------------------------------------------------------------------------
-- EVENT_TYPES_REGISTRY: Event type definitions
-- Written by: enrichment
-- Read by: enrichment
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS event_types_registry (
    event_type TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    description TEXT,
    icon TEXT,
    category TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- ============================================================================
-- INDEXES
-- ============================================================================

-- Posters
CREATE INDEX IF NOT EXISTS idx_posters_status ON posters(status);
CREATE INDEX IF NOT EXISTS idx_posters_vision_status ON posters(vision_status);
CREATE INDEX IF NOT EXISTS idx_posters_uploaded_by ON posters(uploaded_by);
CREATE INDEX IF NOT EXISTS idx_posters_compiled_at ON posters(compiled_at);
CREATE INDEX IF NOT EXISTS idx_posters_search_blob ON posters USING gin(search_blob);
CREATE INDEX IF NOT EXISTS idx_posters_search_tsv ON posters USING gin(search_tsv);
CREATE INDEX IF NOT EXISTS idx_posters_search_blob_event_datetime ON posters((search_blob ->> 'event_datetime'));
CREATE INDEX IF NOT EXISTS idx_posters_search_blob_venue_city ON posters((search_blob ->> 'venue_city'));
CREATE INDEX IF NOT EXISTS idx_posters_search_blob_venue_city_lower ON posters((LOWER(search_blob ->> 'venue_city')));
CREATE INDEX IF NOT EXISTS idx_posters_search_blob_event_type_lower ON posters((LOWER(search_blob ->> 'event_type')));
CREATE INDEX IF NOT EXISTS idx_posters_search_blob_venue_name_lower ON posters((LOWER(search_blob ->> 'venue_name')));

-- Events
CREATE INDEX IF NOT EXISTS idx_events_poster_id ON events(poster_id);
CREATE INDEX IF NOT EXISTS idx_events_is_recurring ON events(is_recurring) WHERE is_recurring = true;
CREATE INDEX IF NOT EXISTS idx_events_is_multi_day ON events(is_multi_day);
CREATE INDEX IF NOT EXISTS idx_events_recurrence_pattern ON events(recurrence_pattern) WHERE recurrence_pattern IS NOT NULL;

-- Entities
CREATE INDEX IF NOT EXISTS idx_entities_poster_id ON entities(poster_id);

-- Vision analysis
CREATE INDEX IF NOT EXISTS idx_vision_analysis_updated_at ON vision_analysis(updated_at);
CREATE INDEX IF NOT EXISTS idx_vision_analysis_event_type ON vision_analysis(event_type) WHERE event_type IS NOT NULL;

-- API metrics
CREATE INDEX IF NOT EXISTS idx_api_call_metrics_poster_id ON api_call_metrics(poster_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_api_call_metrics_run_id ON api_call_metrics(run_id);
CREATE INDEX IF NOT EXISTS idx_api_call_metrics_provider ON api_call_metrics(provider, created_at DESC);

-- Search telemetry
CREATE INDEX IF NOT EXISTS idx_search_telemetry_created_at ON search_telemetry(created_at);
CREATE INDEX IF NOT EXISTS idx_search_telemetry_user_id ON search_telemetry(user_id);
CREATE INDEX IF NOT EXISTS idx_search_telemetry_anon_id ON search_telemetry(anon_id);
CREATE INDEX IF NOT EXISTS idx_search_telemetry_event_name ON search_telemetry(event_name);
CREATE INDEX IF NOT EXISTS idx_api_call_metrics_stage ON api_call_metrics(stage, created_at DESC);

-- Reliability + FinOps + Acquisition rollups
CREATE INDEX IF NOT EXISTS idx_ops_sentry_project_stats_day ON ops_sentry_project_stats_daily(day);
CREATE INDEX IF NOT EXISTS idx_ops_sentry_top_issues_day ON ops_sentry_top_issues_daily(day);
CREATE INDEX IF NOT EXISTS idx_ops_sentry_top_issues_project_day
    ON ops_sentry_top_issues_daily(project_slug, day);
CREATE INDEX IF NOT EXISTS idx_finance_costs_daily_day ON finance_costs_daily(day);
CREATE INDEX IF NOT EXISTS idx_finance_gcp_costs_daily_day ON finance_gcp_costs_daily(day);
CREATE INDEX IF NOT EXISTS idx_finance_gcp_costs_daily_project ON finance_gcp_costs_daily(project_id);
CREATE INDEX IF NOT EXISTS idx_finance_openrouter_usage_daily_day ON finance_openrouter_usage_daily(day);
CREATE INDEX IF NOT EXISTS idx_ga_daily_acquisition_day ON ga_daily_acquisition(day);
CREATE INDEX IF NOT EXISTS idx_ga_daily_geo_device_day ON ga_daily_geo_device(day);

-- Consent records
CREATE INDEX IF NOT EXISTS idx_consent_records_created_at ON consent_records(created_at);
CREATE INDEX IF NOT EXISTS idx_consent_records_user_id ON consent_records(user_id);

-- Poster costs
CREATE INDEX IF NOT EXISTS idx_poster_costs_last_updated ON poster_costs(last_updated DESC);

-- Poster drafts
CREATE INDEX IF NOT EXISTS idx_poster_drafts_user_email ON poster_drafts(user_email);
CREATE INDEX IF NOT EXISTS idx_poster_drafts_updated_at ON poster_drafts(updated_at DESC);

-- Entity cache
CREATE INDEX IF NOT EXISTS idx_entity_cache_lookup ON entity_cache(normalized_name, entity_type, region);

-- Event types registry
CREATE INDEX IF NOT EXISTS idx_event_types_registry_category ON event_types_registry(category);

-- ============================================================================
-- ROW LEVEL SECURITY (RLS)
-- ============================================================================

-- Enable RLS on all tables
ALTER TABLE posters ENABLE ROW LEVEL SECURITY;
ALTER TABLE events ENABLE ROW LEVEL SECURITY;
ALTER TABLE entities ENABLE ROW LEVEL SECURITY;
ALTER TABLE vision_analysis ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE poster_drafts ENABLE ROW LEVEL SECURITY;
ALTER TABLE event_likes ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_call_metrics ENABLE ROW LEVEL SECURITY;
ALTER TABLE poster_costs ENABLE ROW LEVEL SECURITY;
ALTER TABLE search_telemetry ENABLE ROW LEVEL SECURITY;
ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops_sentry_project_stats_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops_sentry_top_issues_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE finance_costs_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE finance_gcp_costs_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE finance_openrouter_usage_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE ga_daily_acquisition ENABLE ROW LEVEL SECURITY;
ALTER TABLE ga_daily_geo_device ENABLE ROW LEVEL SECURITY;
ALTER TABLE entity_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE event_types_registry ENABLE ROW LEVEL SECURITY;

-- ============================================================================
-- RLS POLICIES: Public read access
-- ============================================================================

-- Anyone can view compiled posters
CREATE POLICY "Anyone can view compiled posters" ON posters
    FOR SELECT USING (status IN ('enriched', 'compiled'));

-- Anyone can view events
CREATE POLICY "Anyone can view events" ON events
    FOR SELECT USING (true);

-- Anyone can view entities
CREATE POLICY "Anyone can view entities" ON entities
    FOR SELECT USING (true);

-- Anyone can view vision analysis
CREATE POLICY "Anyone can view vision analysis" ON vision_analysis
    FOR SELECT USING (true);

-- ============================================================================
-- Event types registry
-- ============================================================================

CREATE POLICY "Anyone can view event types" ON event_types_registry
    FOR SELECT USING (true);

-- ============================================================================
-- RLS POLICIES: User-scoped access
-- ============================================================================

-- User profiles: users can only see/edit their own
CREATE POLICY "Users can view own profile" ON user_profiles
    FOR SELECT USING (auth.uid() = id);
CREATE POLICY "Users can insert own profile" ON user_profiles
    FOR INSERT WITH CHECK (auth.uid() = id);
CREATE POLICY "Users can update own profile" ON user_profiles
    FOR UPDATE USING (auth.uid() = id);

-- Poster drafts: users can only see/edit their own (matched by email)
CREATE POLICY "Users can view own drafts" ON poster_drafts
    FOR SELECT USING (auth.jwt() ->> 'email' = user_email);
CREATE POLICY "Users can insert own drafts" ON poster_drafts
    FOR INSERT WITH CHECK (auth.jwt() ->> 'email' = user_email);
CREATE POLICY "Users can update own drafts" ON poster_drafts
    FOR UPDATE USING (auth.jwt() ->> 'email' = user_email);
CREATE POLICY "Users can delete own drafts" ON poster_drafts
    FOR DELETE USING (auth.jwt() ->> 'email' = user_email);

-- Event likes: users can only see/edit their own
CREATE POLICY "Users can view own likes" ON event_likes
    FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users can insert own likes" ON event_likes
    FOR INSERT WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Users can delete own likes" ON event_likes
    FOR DELETE USING (auth.uid() = user_id);

-- Search telemetry: admin-only (no public policies; service_role bypasses RLS)
-- Consent records: admin-only (no public policies; service_role bypasses RLS)

-- ============================================================================
-- Privileges: prevent client-side writes (service_role bypasses RLS)
-- ============================================================================

REVOKE INSERT, UPDATE, DELETE ON posters FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON events FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON entities FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON vision_analysis FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON api_call_metrics FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON poster_costs FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON entity_cache FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON event_types_registry FROM anon, authenticated;

-- ============================================================================
-- STORAGE BUCKETS
-- ============================================================================
INSERT INTO storage.buckets (id, name, public)
VALUES ('posters', 'posters', true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO storage.buckets (id, name, public)
VALUES ('drafts', 'drafts', false)
ON CONFLICT (id) DO NOTHING;

INSERT INTO storage.buckets (id, name, public)
VALUES ('user-avatars', 'user-avatars', false)
ON CONFLICT (id) DO NOTHING;

-- ============================================================================
-- STORAGE BUCKET POLICIES
-- ============================================================================
-- NOTE: Backend services use service_role which bypasses RLS entirely.
-- These policies only affect direct Supabase client access.
-- Public read is allowed for serving images; writes are restricted.

-- Public can read images (for serving on website)
CREATE POLICY "Allow public read" ON storage.objects
    FOR SELECT TO public USING (bucket_id = 'posters');

CREATE POLICY "Users can view own draft files" ON storage.objects
    FOR SELECT TO authenticated
    USING (
        bucket_id = 'drafts'
        AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
    );

CREATE POLICY "Users can upload own draft files" ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (
        bucket_id = 'drafts'
        AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
    );

CREATE POLICY "Users can update own draft files" ON storage.objects
    FOR UPDATE TO authenticated
    USING (
        bucket_id = 'drafts'
        AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
    );

CREATE POLICY "Users can delete own draft files" ON storage.objects
    FOR DELETE TO authenticated
    USING (
        bucket_id = 'drafts'
        AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
    );

CREATE POLICY "Users can view own avatar files" ON storage.objects
    FOR SELECT TO authenticated
    USING (
        bucket_id = 'user-avatars'
        AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
    );

CREATE POLICY "Users can upload own avatar files" ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (
        bucket_id = 'user-avatars'
        AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
    );

CREATE POLICY "Users can update own avatar files" ON storage.objects
    FOR UPDATE TO authenticated
    USING (
        bucket_id = 'user-avatars'
        AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
    );

CREATE POLICY "Users can delete own avatar files" ON storage.objects
    FOR DELETE TO authenticated
    USING (
        bucket_id = 'user-avatars'
        AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
    );

-- ============================================================================
-- END OF SCHEMA
-- ============================================================================
