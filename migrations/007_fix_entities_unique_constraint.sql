-- Migration: Fix entities unique constraint to include poster_id
-- Issue: Old constraint (name, entity_type) means shared entities across posters
-- Fix: New constraint (poster_id, name, entity_type) allows same entity per poster

-- Drop the old unique constraint (if it exists)
-- Note: The constraint name may vary, common patterns are checked
DO $$
BEGIN
    -- Try dropping by common constraint names
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'entities_name_entity_type_key') THEN
        ALTER TABLE entities DROP CONSTRAINT entities_name_entity_type_key;
        RAISE NOTICE 'Dropped constraint: entities_name_entity_type_key';
    END IF;
    
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'unique_name_type') THEN
        ALTER TABLE entities DROP CONSTRAINT unique_name_type;
        RAISE NOTICE 'Dropped constraint: unique_name_type';
    END IF;
    
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'entities_name_type_unique') THEN
        ALTER TABLE entities DROP CONSTRAINT entities_name_type_unique;
        RAISE NOTICE 'Dropped constraint: entities_name_type_unique';
    END IF;
    
    -- Also try dropping any unique index
    IF EXISTS (SELECT 1 FROM pg_indexes WHERE indexname = 'entities_name_entity_type_idx') THEN
        DROP INDEX entities_name_entity_type_idx;
        RAISE NOTICE 'Dropped index: entities_name_entity_type_idx';
    END IF;
END $$;

-- Create new unique constraint including poster_id
-- This allows the same entity (e.g., "EKKO venue") to exist for each poster
CREATE UNIQUE INDEX IF NOT EXISTS entities_poster_name_type_idx 
    ON entities (poster_id, name, entity_type);

-- Verify the new constraint
SELECT indexname, indexdef 
FROM pg_indexes 
WHERE tablename = 'entities' AND indexname LIKE '%poster%';

