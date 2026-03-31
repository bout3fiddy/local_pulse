-- Add breadcrumbs column to reviewer_feedback for interaction trail before feedback.
ALTER TABLE public.reviewer_feedback
    ADD COLUMN IF NOT EXISTS breadcrumbs JSONB;
