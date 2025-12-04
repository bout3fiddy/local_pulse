-- Check poster by poster_id from the URL
-- Poster ID: 4278ee78-17ec-4d8a-8a65-e3359ee6b5f8

SELECT 
    poster_id,
    file_path,
    status,
    enriched_at,
    (SELECT COUNT(*) FROM entities WHERE poster_id = p.poster_id) as entities_count,
    (SELECT COUNT(*) FROM events WHERE poster_id = p.poster_id) as events_count,
    (SELECT COUNT(*) FROM vision_analysis WHERE poster_id = p.poster_id) as vision_count
FROM posters p
WHERE poster_id = '4278ee78-17ec-4d8a-8a65-e3359ee6b5f8';

