-- Curator attribution per poster
CREATE TABLE IF NOT EXISTS poster_curators (
    poster_id UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    curator_email TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (poster_id, curator_email)
);

CREATE INDEX IF NOT EXISTS poster_curators_curator_email_idx
    ON poster_curators (curator_email);

-- Artist/illustrator credits per poster
CREATE TABLE IF NOT EXISTS poster_artist_credits (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    poster_id UUID NOT NULL REFERENCES posters(poster_id) ON DELETE CASCADE,
    artist_name TEXT NOT NULL,
    artist_slug TEXT NOT NULL,
    role TEXT,
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (poster_id, artist_slug)
);

CREATE INDEX IF NOT EXISTS poster_artist_credits_artist_slug_idx
    ON poster_artist_credits (artist_slug);

CREATE INDEX IF NOT EXISTS poster_artist_credits_poster_idx
    ON poster_artist_credits (poster_id);
