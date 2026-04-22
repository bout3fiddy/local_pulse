-- Functional indexes matching the WP-03 owner-email compare shape.
-- Routes compare with `LOWER(TRIM(col)) = LOWER(TRIM($N))` so that
-- historical mixed-case rows round-trip. Without these indexes the
-- existing `idx_posters_uploaded_by` and `idx_poster_drafts_user_email`
-- (plain-column btrees) do not apply to the function call and the owner
-- lookups on /my-posters, draft list, and findActiveDraftByPosterSha
-- fall back to seq-scan.

CREATE INDEX IF NOT EXISTS idx_posters_lower_trim_uploaded_by
    ON posters ((LOWER(TRIM(uploaded_by))));

CREATE INDEX IF NOT EXISTS idx_poster_drafts_lower_trim_user_email
    ON poster_drafts ((LOWER(TRIM(user_email))));
