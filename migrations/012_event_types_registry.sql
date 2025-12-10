-- ============================================================================
-- EVENT TYPES REGISTRY MIGRATION
-- ============================================================================
-- Purpose: Create registry table for tracking event types dynamically
-- Use when: Implementing self-learning event type system
-- ============================================================================

-- Create event_types registry table
CREATE TABLE IF NOT EXISTS event_types (
    event_type TEXT PRIMARY KEY,
    created_at TIMESTAMP DEFAULT NOW(),
    usage_count INTEGER DEFAULT 1,
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Create index for faster lookups
CREATE INDEX IF NOT EXISTS idx_event_types_usage_count ON event_types(usage_count DESC);

-- Insert initial event types from existing data (if any)
INSERT INTO event_types (event_type, usage_count, created_at, updated_at)
SELECT DISTINCT 
    event_type,
    COUNT(*)::INTEGER as usage_count,
    MIN(created_at) as created_at,
    MAX(updated_at) as updated_at
FROM vision_analysis
WHERE event_type IS NOT NULL
GROUP BY event_type
ON CONFLICT (event_type) DO UPDATE SET
    usage_count = event_types.usage_count + EXCLUDED.usage_count,
    updated_at = EXCLUDED.updated_at;

SELECT 'Event types registry migration complete!' AS status;

