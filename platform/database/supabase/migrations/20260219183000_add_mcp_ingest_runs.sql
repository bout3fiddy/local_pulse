-- Durable ingest run state for MCP apply_draft/get_run_status flows

CREATE TABLE IF NOT EXISTS public.mcp_ingest_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    draft_id UUID NOT NULL REFERENCES public.poster_drafts(id) ON DELETE CASCADE,
    owner_email TEXT NOT NULL,
    status TEXT NOT NULL
        CHECK (status IN ('queued', 'processing', 'compiled', 'failed', 'duplicate', 'rejected')),
    poster_id UUID NULL,
    event_url TEXT NULL,
    error_message TEXT NULL,
    blockers JSONB NOT NULL DEFAULT '[]'::jsonb,
    idempotency_key TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_mcp_ingest_runs_owner_updated
    ON public.mcp_ingest_runs(owner_email, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_mcp_ingest_runs_draft_created
    ON public.mcp_ingest_runs(draft_id, created_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_mcp_ingest_runs_owner_draft_idempotency
    ON public.mcp_ingest_runs(owner_email, draft_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;
