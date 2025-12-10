-- ============================================================================
-- RECURRING EVENTS MIGRATION
-- ============================================================================
-- Purpose: Add support for recurring events (e.g., "every Tuesday")
-- Use when: Implementing recurring event detection and filtering
-- ============================================================================

-- Add recurring event support columns
ALTER TABLE events ADD COLUMN IF NOT EXISTS is_recurring BOOLEAN DEFAULT FALSE;
ALTER TABLE events ADD COLUMN IF NOT EXISTS recurrence_pattern TEXT;
-- Examples: "every_tuesday", "weekly", "monthly", "first_saturday_of_month"

-- Create index for recurring event queries
CREATE INDEX IF NOT EXISTS idx_events_is_recurring ON events(is_recurring) WHERE is_recurring = TRUE;
CREATE INDEX IF NOT EXISTS idx_events_recurrence_pattern ON events(recurrence_pattern) WHERE recurrence_pattern IS NOT NULL;

SELECT 'Recurring events migration complete!' AS status;
