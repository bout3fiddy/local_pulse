ALTER TABLE poster_artist_credits
    ADD COLUMN IF NOT EXISTS instagram_url TEXT,
    ADD COLUMN IF NOT EXISTS website_url TEXT;

COMMENT ON COLUMN poster_artist_credits.instagram_url IS 'Instagram URL for credited visual artist (if provided).';
COMMENT ON COLUMN poster_artist_credits.website_url IS 'Official website URL for credited visual artist (if provided).';
