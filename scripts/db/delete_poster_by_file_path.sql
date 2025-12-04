-- Delete poster and all enrichment data by file_path
-- File: gs://localpulse-posters/storage/posters/accepted/20251203_134701_ac0d05fc.jpg
-- 
-- Usage: Execute this script in GCP Cloud SQL console or via psql
-- 
-- This script will:
-- 1. Find the poster_id by file_path
-- 2. Delete all related entities
-- 3. Delete all related events
-- 4. Delete vision_analysis records
-- 5. Delete the poster record itself

DO $$
DECLARE
    v_poster_id UUID;
    v_entities_count INTEGER;
    v_events_count INTEGER;
    v_vision_count INTEGER;
BEGIN
    -- Find poster_id by file_path
    SELECT poster_id INTO v_poster_id 
    FROM posters 
    WHERE file_path = 'gs://localpulse-posters/storage/posters/accepted/20251203_134701_ac0d05fc.jpg';
    
    IF v_poster_id IS NOT NULL THEN
        -- Count what will be deleted
        SELECT COUNT(*) INTO v_entities_count FROM entities WHERE poster_id = v_poster_id;
        SELECT COUNT(*) INTO v_events_count FROM events WHERE poster_id = v_poster_id;
        SELECT COUNT(*) INTO v_vision_count FROM vision_analysis WHERE poster_id = v_poster_id;
        
        RAISE NOTICE 'Found poster_id: %', v_poster_id;
        RAISE NOTICE 'Will delete: % entities, % events, % vision_analysis records', 
            v_entities_count, v_events_count, v_vision_count;
        
        -- Delete related data (order matters due to foreign keys)
        DELETE FROM entities WHERE poster_id = v_poster_id;
        DELETE FROM events WHERE poster_id = v_poster_id;
        DELETE FROM vision_analysis WHERE poster_id = v_poster_id;
        DELETE FROM posters WHERE poster_id = v_poster_id;
        
        RAISE NOTICE 'Successfully deleted poster % and all enrichment data', v_poster_id;
    ELSE
        RAISE NOTICE 'Poster not found with file_path: gs://localpulse-posters/storage/posters/accepted/20251203_134701_ac0d05fc.jpg';
    END IF;
END $$;

