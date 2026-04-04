-- Add browser diagnostic columns to reviewer_feedback for triaging
-- browser-specific rendering issues (e.g. Firefox layout bugs).
ALTER TABLE public.reviewer_feedback
    ADD COLUMN IF NOT EXISTS user_agent TEXT,
    ADD COLUMN IF NOT EXISTS screen_width INTEGER,
    ADD COLUMN IF NOT EXISTS screen_height INTEGER,
    ADD COLUMN IF NOT EXISTS device_pixel_ratio DOUBLE PRECISION;
