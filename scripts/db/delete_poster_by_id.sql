-- Delete poster and all enrichment data by poster_id
-- Poster ID: 4278ee78-17ec-4d8a-8a65-e3359ee6b5f8
-- 
-- Usage: Execute this script in GCP Cloud SQL console or via psql
-- 
-- This script will:
-- 1. Delete all related entities
-- 2. Delete all related events
-- 3. Delete vision_analysis records
-- 4. Delete the poster record itself

DO $$
DECLARE
    v_poster_id UUID := '4278ee78-17ec-4d8a-8a65-e3359ee6b5f8';
    v_entities_count INTEGER;
    v_events_count INTEGER;
    v_vision_count INTEGER;
    v_file_path TEXT;
BEGIN
    -- Get file_path for reference
    SELECT file_path INTO v_file_path FROM posters WHERE poster_id = v_poster_id;
    
    IF v_file_path IS NOT NULL THEN
        -- Count what will be deleted
        SELECT COUNT(*) INTO v_entities_count FROM entities WHERE poster_id = v_poster_id;
        SELECT COUNT(*) INTO v_events_count FROM events WHERE poster_id = v_poster_id;
        SELECT COUNT(*) INTO v_vision_count FROM vision_analysis WHERE poster_id = v_poster_id;
        
        RAISE NOTICE 'Found poster_id: %', v_poster_id;
        RAISE NOTICE 'File path: %', v_file_path;
        RAISE NOTICE 'Will delete: % entities, % events, % vision_analysis records', 
            v_entities_count, v_events_count, v_vision_count;
        
        -- Delete related data (order matters due to foreign keys)
        DELETE FROM entities WHERE poster_id = v_poster_id;
        DELETE FROM events WHERE poster_id = v_poster_id;
        DELETE FROM vision_analysis WHERE poster_id = v_poster_id;
        DELETE FROM posters WHERE poster_id = v_poster_id;
        
        RAISE NOTICE 'Successfully deleted poster % and all enrichment data', v_poster_id;
    ELSE
        RAISE NOTICE 'Poster not found with poster_id: %', v_poster_id;
    END IF;
END $$;

