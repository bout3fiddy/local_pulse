-- Unify entities.social_media (flat dict) and entities.urls (typed array)
-- into a single entities.links JSONB column shaped as list[{type, url}].
--
-- Backfill merges both sources with (type, url) dedupe, then drops the
-- legacy columns. Hard cutover: no code path should read the legacy shape
-- after this migration runs.

ALTER TABLE entities
    ADD COLUMN IF NOT EXISTS links JSONB NOT NULL DEFAULT '[]'::jsonb;

UPDATE entities
SET links = COALESCE(
    (
        SELECT jsonb_agg(entry ORDER BY entry->>'type', entry->>'url')
        FROM (
            SELECT DISTINCT jsonb_build_object('type', key, 'url', value) AS entry
            FROM jsonb_each_text(COALESCE(social_media, '{}'::jsonb))
            WHERE value IS NOT NULL AND value <> ''

            UNION

            SELECT DISTINCT jsonb_build_object('type', elem->>'type', 'url', elem->>'url') AS entry
            FROM jsonb_array_elements(COALESCE(urls, '[]'::jsonb)) AS elem
            WHERE jsonb_typeof(elem) = 'object'
              AND elem ? 'type' AND elem ? 'url'
              AND elem->>'type' <> '' AND elem->>'url' <> ''
        ) merged
    ),
    '[]'::jsonb
)
WHERE (social_media IS NOT NULL AND social_media <> '{}'::jsonb)
   OR (urls IS NOT NULL AND urls <> '[]'::jsonb);

ALTER TABLE entities DROP COLUMN IF EXISTS social_media;
ALTER TABLE entities DROP COLUMN IF EXISTS urls;
