-- ============================================================================
-- SEARCH TELEMETRY + AVATAR STORAGE
-- ============================================================================

-- ---------------------------------------------------------------------------
-- SEARCH_TELEMETRY: anonymized search analytics (admin-only access)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS search_telemetry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ DEFAULT now(),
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
    ip_region TEXT
);

COMMENT ON TABLE search_telemetry IS 'Anonymized search telemetry for analytics and audit (admin-only)';

CREATE INDEX IF NOT EXISTS idx_search_telemetry_created_at ON search_telemetry (created_at);
CREATE INDEX IF NOT EXISTS idx_search_telemetry_user_id ON search_telemetry (user_id);
CREATE INDEX IF NOT EXISTS idx_search_telemetry_anon_id ON search_telemetry (anon_id);

ALTER TABLE search_telemetry ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------------------
-- STORAGE BUCKET: user-avatars (private)
-- ---------------------------------------------------------------------------
INSERT INTO storage.buckets (id, name, public)
VALUES ('user-avatars', 'user-avatars', false)
ON CONFLICT (id) DO NOTHING;

-- Allow authenticated users to manage their own avatar files (service_role bypasses RLS).
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_policies
        WHERE schemaname = 'storage'
          AND tablename = 'objects'
          AND policyname = 'Users can view own avatar files'
    ) THEN
        CREATE POLICY "Users can view own avatar files" ON storage.objects
            FOR SELECT TO authenticated
            USING (
                bucket_id = 'user-avatars'
                AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_policies
        WHERE schemaname = 'storage'
          AND tablename = 'objects'
          AND policyname = 'Users can upload own avatar files'
    ) THEN
        CREATE POLICY "Users can upload own avatar files" ON storage.objects
            FOR INSERT TO authenticated
            WITH CHECK (
                bucket_id = 'user-avatars'
                AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_policies
        WHERE schemaname = 'storage'
          AND tablename = 'objects'
          AND policyname = 'Users can update own avatar files'
    ) THEN
        CREATE POLICY "Users can update own avatar files" ON storage.objects
            FOR UPDATE TO authenticated
            USING (
                bucket_id = 'user-avatars'
                AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
            );
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_policies
        WHERE schemaname = 'storage'
          AND tablename = 'objects'
          AND policyname = 'Users can delete own avatar files'
    ) THEN
        CREATE POLICY "Users can delete own avatar files" ON storage.objects
            FOR DELETE TO authenticated
            USING (
                bucket_id = 'user-avatars'
                AND (storage.foldername(name))[1] = (SELECT auth.uid()::text)
            );
    END IF;
END $$;
