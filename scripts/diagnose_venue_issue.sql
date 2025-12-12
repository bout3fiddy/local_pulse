-- Diagnose venue resolution issue for poster 86fc06c2-b9cc-4052-94d3-cc0204cc7482

-- Check poster metadata
SELECT 
    poster_id,
    location_hint,
    status,
    file_path
FROM posters
WHERE poster_id = '86fc06c2-b9cc-4052-94d3-cc0204cc7482';

-- Check vision_analysis for extracted entities
SELECT 
    poster_id,
    jsonb_array_length(extracted_entities) as entity_count,
    jsonb_pretty(extracted_entities) as entities
FROM vision_analysis
WHERE poster_id = '86fc06c2-b9cc-4052-94d3-cc0204cc7482';

-- Check if any venue entities exist
SELECT 
    e.name,
    e.entity_type,
    e.confidence,
    e.google_places->>'formatted_address' as address,
    e.google_places->>'place_id' as place_id
FROM entities e
WHERE e.poster_id = '86fc06c2-b9cc-4052-94d3-cc0204cc7482'
  AND e.entity_type = 'venue';

-- Compare with working Taalcafe poster (if you know its ID)
-- Replace 'TAALCAFE_POSTER_ID' with the actual ID
-- SELECT 
--     p.poster_id,
--     p.location_hint,
--     e.name as venue_name,
--     e.google_places->>'formatted_address' as address
-- FROM posters p
-- LEFT JOIN entities e ON p.poster_id = e.poster_id AND e.entity_type = 'venue'
-- WHERE p.poster_id = 'TAALCAFE_POSTER_ID';
