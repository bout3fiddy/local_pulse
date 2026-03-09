-- Add poster_media and poster_draft_media tables for multi-image/video uploads
-- Safe additive migration per project rules

CREATE TABLE IF NOT EXISTS poster_media (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    media_type TEXT NOT NULL CHECK (media_type IN ('image', 'video')),
    storage_path TEXT NOT NULL,
    preview_path TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    width INTEGER,
    height INTEGER,
    duration_seconds NUMERIC,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_poster_media_poster_order
    ON poster_media (poster_id, sort_order);

CREATE INDEX IF NOT EXISTS idx_poster_media_poster_primary
    ON poster_media (poster_id, is_primary);

CREATE TABLE IF NOT EXISTS poster_draft_media (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    draft_id UUID NOT NULL REFERENCES poster_drafts(id) ON DELETE CASCADE,
    media_type TEXT NOT NULL CHECK (media_type IN ('image', 'video')),
    storage_path TEXT NOT NULL,
    preview_path TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_poster_draft_media_draft_order
    ON poster_draft_media (draft_id, sort_order);

CREATE INDEX IF NOT EXISTS idx_poster_draft_media_draft_primary
    ON poster_draft_media (draft_id, is_primary);

-- Access control is enforced in the application layer after the Supabase auth removal.
