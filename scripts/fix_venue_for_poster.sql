-- Fix venue resolution for poster 86fc06c2-b9cc-4052-94d3-cc0204cc7482
-- Add location_hint to help Google Places disambiguate "De Sering"

UPDATE posters
SET location_hint = 'Amsterdam, Netherlands'
WHERE poster_id = '86fc06c2-b9cc-4052-94d3-cc0204cc7482';

-- Verify the update
SELECT 
    poster_id,
    location_hint,
    status,
    file_path
FROM posters
WHERE poster_id = '86fc06c2-b9cc-4052-94d3-cc0204cc7482';
