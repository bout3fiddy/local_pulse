-- User identity mapping table for Supabase -> WorkOS migration.
-- Maps WorkOS user IDs to legacy Supabase UUIDs so existing
-- user_profiles and user_likes rows remain accessible.

CREATE TABLE IF NOT EXISTS public.user_identity_map (
    workos_user_id TEXT PRIMARY KEY,
    legacy_user_id UUID,
    email TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_user_identity_map_email
    ON public.user_identity_map (email);

CREATE INDEX IF NOT EXISTS idx_user_identity_map_legacy
    ON public.user_identity_map (legacy_user_id)
    WHERE legacy_user_id IS NOT NULL;
