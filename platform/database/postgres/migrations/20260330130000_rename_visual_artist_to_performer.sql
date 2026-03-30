-- Rename entity_type "visual_artist" → "performer" to match updated EntityType enum.

-- Delete conflicting rows where both types exist for the same (poster_id, name).
-- Keep the "performer" row since it's the target type.
DELETE FROM entities
WHERE entity_type = 'visual_artist'
  AND (poster_id, name) IN (
    SELECT poster_id, name FROM entities WHERE entity_type = 'performer'
  );

-- Rename remaining visual_artist rows.
UPDATE entities
SET entity_type = 'performer',
    updated_at = NOW()
WHERE entity_type = 'visual_artist';

-- Also rename in entity_cache to avoid cache misses.
DELETE FROM entity_cache
WHERE entity_type = 'visual_artist'
  AND (normalized_name, region) IN (
    SELECT normalized_name, region FROM entity_cache WHERE entity_type = 'performer'
  );

UPDATE entity_cache
SET entity_type = 'performer'
WHERE entity_type = 'visual_artist';
