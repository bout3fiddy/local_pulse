-- Align legacy mcp_ingest_runs schemas with the MCP ingest contract.
-- Handles environments where an earlier table shape still requires user_id.

DO $$
BEGIN
    IF to_regclass('public.mcp_ingest_runs') IS NULL THEN
        RETURN;
    END IF;

    ALTER TABLE public.mcp_ingest_runs
        ADD COLUMN IF NOT EXISTS owner_email TEXT,
        ADD COLUMN IF NOT EXISTS poster_id UUID,
        ADD COLUMN IF NOT EXISTS event_url TEXT,
        ADD COLUMN IF NOT EXISTS error_message TEXT,
        ADD COLUMN IF NOT EXISTS blockers JSONB DEFAULT '[]'::jsonb,
        ADD COLUMN IF NOT EXISTS idempotency_key TEXT,
        ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW(),
        ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();

    UPDATE public.mcp_ingest_runs
    SET owner_email = d.user_email
    FROM public.poster_drafts d
    WHERE public.mcp_ingest_runs.owner_email IS NULL
      AND public.mcp_ingest_runs.draft_id = d.id;

    UPDATE public.mcp_ingest_runs
    SET blockers = '[]'::jsonb
    WHERE blockers IS NULL;

    ALTER TABLE public.mcp_ingest_runs
        ALTER COLUMN blockers SET DEFAULT '[]'::jsonb;

    ALTER TABLE public.mcp_ingest_runs
        ALTER COLUMN blockers SET NOT NULL;

    IF EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'mcp_ingest_runs'
          AND column_name = 'user_id'
    ) THEN
        ALTER TABLE public.mcp_ingest_runs
            ALTER COLUMN user_id DROP NOT NULL;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_mcp_ingest_runs_owner_updated
    ON public.mcp_ingest_runs(owner_email, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_mcp_ingest_runs_draft_created
    ON public.mcp_ingest_runs(draft_id, created_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_mcp_ingest_runs_owner_draft_idempotency
    ON public.mcp_ingest_runs(owner_email, draft_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;
