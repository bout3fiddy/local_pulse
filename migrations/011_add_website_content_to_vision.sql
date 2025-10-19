-- Migration 011: Add website_content column to vision_analysis table
-- Purpose: Store LLM-synthesized event context from websites in vision stage
-- Date: 2025-10-19

-- Add website_content column to vision_analysis table
ALTER TABLE vision_analysis 
ADD COLUMN IF NOT EXISTS website_content TEXT DEFAULT '';

-- Add comment for documentation
COMMENT ON COLUMN vision_analysis.website_content IS 
'LLM-synthesized event context from website scraped during vision stage';

