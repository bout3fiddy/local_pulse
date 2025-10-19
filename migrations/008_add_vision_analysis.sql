-- Migration 008: Add Vision Analysis Table for Three-Stage Pipeline
-- Purpose: Separate vision/OCR results from external enrichment
-- Date: 2025-10-19

-- Store vision/OCR results separately from enrichment
CREATE TABLE IF NOT EXISTS vision_analysis (
    poster_id UUID PRIMARY KEY REFERENCES posters(poster_id) ON DELETE CASCADE,
    
    -- Vision model metadata
    vision_model TEXT NOT NULL,
    prompt_version TEXT NOT NULL DEFAULT 'v1',
    
    -- Raw extracted data
    vision_result JSONB NOT NULL,
    poster_text TEXT,
    text_hash TEXT,
    
    -- Extracted structured data
    extracted_entities JSONB,
    extracted_events JSONB,
    vision_context JSONB,
    
    -- Processing metadata
    processing_time FLOAT,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Add status tracking columns to posters table
DO $$ 
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'posters' AND column_name = 'vision_status'
    ) THEN
        ALTER TABLE posters ADD COLUMN vision_status TEXT DEFAULT 'pending_vision';
    END IF;
    
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'posters' AND column_name = 'vision_completed_at'
    ) THEN
        ALTER TABLE posters ADD COLUMN vision_completed_at TIMESTAMP;
    END IF;
END $$;

-- Indexes for efficient queries
CREATE INDEX IF NOT EXISTS idx_vision_prompt_version 
ON vision_analysis(prompt_version);

CREATE INDEX IF NOT EXISTS idx_posters_vision_status 
ON posters(vision_status) 
WHERE vision_status IN ('pending_vision', 'vision_failed');

-- Add comment for documentation
COMMENT ON TABLE vision_analysis IS 'Stage 2 output: Vision/OCR analysis separated from external enrichment';
COMMENT ON COLUMN vision_analysis.prompt_version IS 'Track prompt iterations for A/B testing and reprocessing';

