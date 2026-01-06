-- Add published flag to posters to gate visibility until explicit publish
ALTER TABLE posters ADD COLUMN IF NOT EXISTS published BOOLEAN NOT NULL DEFAULT TRUE;

-- Backfill existing rows to published=true (default already true)
UPDATE posters SET published = TRUE WHERE published IS NULL;

CREATE INDEX IF NOT EXISTS idx_posters_published ON posters(published);
