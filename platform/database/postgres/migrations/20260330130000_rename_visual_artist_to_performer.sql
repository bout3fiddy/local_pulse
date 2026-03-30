-- Rename entity_type "visual_artist" → "performer" to match updated EntityType enum.
UPDATE entities
SET entity_type = 'performer',
    updated_at = NOW()
WHERE entity_type = 'visual_artist';
