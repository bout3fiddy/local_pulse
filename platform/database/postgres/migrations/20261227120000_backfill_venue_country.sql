-- Give existing events the country of their venue. New events get it at
-- publish time, from the draft or from the venue lookup. Cities not listed
-- here stay without a country.
UPDATE posters p
SET search_blob = jsonb_set(p.search_blob, '{venue_country}', to_jsonb(c.code))
FROM (VALUES
    ('london', 'GB'),
    ('madrid', 'ES'),
    ('paris', 'FR'),
    ('berlin', 'DE'), ('cologne', 'DE'), ('koln', 'DE'), ('hamburg', 'DE'), ('munich', 'DE'),
    ('antwerp', 'BE'), ('antwerpen', 'BE'), ('brussels', 'BE'), ('brussel', 'BE'), ('ghent', 'BE'), ('gent', 'BE'),
    ('amsterdam', 'NL'), ('utrecht', 'NL'), ('rotterdam', 'NL'), ('den-haag', 'NL'), ('the-hague', 'NL'),
    ('woerden', 'NL'), ('hilversum', 'NL'), ('amersfoort', 'NL'), ('houten', 'NL'), ('amstelveen', 'NL'),
    ('gouda', 'NL'), ('zeist', 'NL'), ('muiden', 'NL'), ('weesp', 'NL'), ('baarn', 'NL'), ('zaandam', 'NL'),
    ('diemen', 'NL')
) AS c(slug, code)
WHERE jsonb_typeof(p.search_blob) = 'object'
  AND p.search_blob->>'venue_country' IS NULL
  AND TRIM(BOTH '-' FROM REGEXP_REPLACE(LOWER(p.search_blob->>'venue_city'), '[^a-z0-9]+', '-', 'g')) = c.slug;
