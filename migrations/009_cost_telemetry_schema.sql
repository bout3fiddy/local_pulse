-- ============================================================================
-- COST TELEMETRY SCHEMA MIGRATION
-- ============================================================================
-- Purpose: Add cost tracking tables for per-poster API call metrics
-- Use when: Implementing cost monitoring infrastructure
-- ============================================================================

-- Table for individual API call metrics
CREATE TABLE IF NOT EXISTS api_call_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    run_id UUID NOT NULL,
    stage TEXT NOT NULL,  -- 'pre_enrichment', 'deep_enrichment', etc.
    provider TEXT NOT NULL,  -- 'openrouter', 'google_cse', 'google_places', etc.
    model TEXT,  -- Model name for LLM calls (e.g., 'google/gemini-2.5-flash-lite')
    operation TEXT,  -- Operation type (e.g., 'custom_search', 'text_search', 'generate_text')
    tokens_input INTEGER DEFAULT 0,
    tokens_output INTEGER DEFAULT 0,
    queries_count INTEGER DEFAULT 0,  -- For Google CSE, number of queries
    cost_usd NUMERIC(12, 8) NOT NULL DEFAULT 0.0,
    metadata JSONB DEFAULT '{}'::jsonb,  -- Additional metadata (query string, generation_id, etc.)
    duration_ms NUMERIC(10, 2) DEFAULT 0.0,
    success BOOLEAN DEFAULT TRUE,
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes for efficient querying
CREATE INDEX IF NOT EXISTS idx_api_call_metrics_poster_id 
    ON api_call_metrics(poster_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_api_call_metrics_provider 
    ON api_call_metrics(provider, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_api_call_metrics_run_id 
    ON api_call_metrics(run_id);

CREATE INDEX IF NOT EXISTS idx_api_call_metrics_stage 
    ON api_call_metrics(stage, created_at DESC);

-- Table for aggregated per-poster cost summaries
CREATE TABLE IF NOT EXISTS poster_costs (
    poster_id UUID PRIMARY KEY REFERENCES posters(poster_id) ON DELETE CASCADE,
    total_cost_usd NUMERIC(12, 8) NOT NULL DEFAULT 0.0,
    llm_cost_usd NUMERIC(12, 8) NOT NULL DEFAULT 0.0,
    cse_cost_usd NUMERIC(12, 8) NOT NULL DEFAULT 0.0,
    places_cost_usd NUMERIC(12, 8) NOT NULL DEFAULT 0.0,
    firecrawl_cost_usd NUMERIC(12, 8) NOT NULL DEFAULT 0.0,
    spotify_cost_usd NUMERIC(12, 8) NOT NULL DEFAULT 0.0,
    other_costs_usd NUMERIC(12, 8) NOT NULL DEFAULT 0.0,
    tokens_input_total INTEGER DEFAULT 0,
    tokens_output_total INTEGER DEFAULT 0,
    llm_calls_count INTEGER DEFAULT 0,
    cse_calls_count INTEGER DEFAULT 0,
    places_calls_count INTEGER DEFAULT 0,
    firecrawl_calls_count INTEGER DEFAULT 0,
    spotify_calls_count INTEGER DEFAULT 0,
    other_calls_count INTEGER DEFAULT 0,
    last_run_id UUID,
    last_updated TIMESTAMPTZ DEFAULT NOW()
);

-- Index for quick lookups
CREATE INDEX IF NOT EXISTS idx_poster_costs_last_updated 
    ON poster_costs(last_updated DESC);

-- Optional: Add cost_summary JSONB column to posters table for quick access
ALTER TABLE posters ADD COLUMN IF NOT EXISTS cost_summary JSONB;

SELECT 'Cost telemetry schema migration complete!' AS status;


