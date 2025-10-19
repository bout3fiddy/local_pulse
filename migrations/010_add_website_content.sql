-- Migration 010: Add website_content column to posters table
-- Purpose: Store LLM-synthesized event context from scraped websites
-- Date: 2025-10-19

-- Add website_content column to posters table
ALTER TABLE posters 
ADD COLUMN IF NOT EXISTS website_content TEXT DEFAULT '';

-- Add comment for documentation
COMMENT ON COLUMN posters.website_content IS 
'LLM-synthesized event context from website scraped during vision stage';

