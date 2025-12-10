-- ============================================================================
-- CONTENT MODERATION MIGRATION
-- ============================================================================
-- Purpose: Add content moderation fields to vision_analysis table
-- Use when: Implementing content safety checks and rejection system
-- ============================================================================

-- Add moderation columns to vision_analysis table
ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS is_safe BOOLEAN DEFAULT true;
ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS rejection_reason TEXT;
ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS rejection_details TEXT;

-- Create index for querying rejected posters
CREATE INDEX IF NOT EXISTS idx_vision_analysis_is_safe ON vision_analysis(is_safe) WHERE is_safe = false;

-- Add status column to posters table for rejection tracking (if not exists)
ALTER TABLE posters ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'pending_vision';

SELECT 'Content moderation migration complete!' AS status;

