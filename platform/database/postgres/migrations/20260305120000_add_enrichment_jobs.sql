-- Postgres-backed enrichment job queue (replaces Pub/Sub)
CREATE TABLE IF NOT EXISTS public.enrichment_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES public.posters(poster_id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 3,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    scheduled_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);

-- Index for the poll query: fetch oldest pending jobs that are due
CREATE INDEX IF NOT EXISTS idx_enrichment_jobs_poll
    ON public.enrichment_jobs (scheduled_at ASC)
    WHERE status = 'pending';

-- Index for looking up jobs by poster_id (dedup checks, status queries)
CREATE INDEX IF NOT EXISTS idx_enrichment_jobs_poster_id
    ON public.enrichment_jobs (poster_id, created_at DESC);
