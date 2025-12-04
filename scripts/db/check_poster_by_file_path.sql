-- Check if poster exists and get its poster_id
-- File: gs://localpulse-posters/storage/posters/accepted/20251203_134701_ac0d05fc.jpg

SELECT 
    poster_id,
    file_path,
    status,
    enriched_at,
    (SELECT COUNT(*) FROM entities WHERE poster_id = p.poster_id) as entities_count,
    (SELECT COUNT(*) FROM events WHERE poster_id = p.poster_id) as events_count,
    (SELECT COUNT(*) FROM vision_analysis WHERE poster_id = p.poster_id) as vision_count
FROM posters p
WHERE file_path = 'gs://localpulse-posters/storage/posters/accepted/20251203_134701_ac0d05fc.jpg';

