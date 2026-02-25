-- MCP token auth and media upload-session persistence
-- Safe additive migration for MCP v1

CREATE TABLE IF NOT EXISTS public.mcp_api_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL,
    token_prefix TEXT NOT NULL,
    scopes TEXT[] NOT NULL DEFAULT '{}',
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    last_used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_mcp_api_tokens_user_id
    ON public.mcp_api_tokens(user_id);

CREATE INDEX IF NOT EXISTS idx_mcp_api_tokens_active
    ON public.mcp_api_tokens(id, revoked_at, expires_at);

CREATE TABLE IF NOT EXISTS public.mcp_upload_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    draft_id UUID NOT NULL REFERENCES public.poster_drafts(id) ON DELETE CASCADE,
    media_type TEXT NOT NULL CHECK (media_type IN ('image', 'video')),
    object_path TEXT NOT NULL,
    expected_mime TEXT NOT NULL,
    expected_size_bytes BIGINT NOT NULL CHECK (expected_size_bytes > 0),
    checksum_sha256 TEXT,
    requested_sort_order INTEGER NOT NULL DEFAULT 0 CHECK (requested_sort_order >= 0),
    requested_is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    status TEXT NOT NULL DEFAULT 'created'
        CHECK (status IN ('created', 'committed', 'attached', 'expired')),
    expires_at TIMESTAMPTZ NOT NULL,
    committed_at TIMESTAMPTZ,
    attached_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_mcp_upload_sessions_user_status
    ON public.mcp_upload_sessions(user_id, status, expires_at);

CREATE INDEX IF NOT EXISTS idx_mcp_upload_sessions_draft
    ON public.mcp_upload_sessions(draft_id, created_at DESC);
