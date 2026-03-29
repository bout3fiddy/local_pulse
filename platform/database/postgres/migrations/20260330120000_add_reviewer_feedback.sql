-- Reviewer annotation feedback for internal QA review sessions.
-- Fully isolated table with no foreign keys for easy removal.

CREATE TABLE IF NOT EXISTS public.reviewer_feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    user_email TEXT NOT NULL,
    page_url TEXT NOT NULL,
    element_selector TEXT,
    element_tag TEXT,
    element_text TEXT,
    click_x INTEGER NOT NULL,
    click_y INTEGER NOT NULL,
    viewport_width INTEGER NOT NULL,
    viewport_height INTEGER NOT NULL,
    comment TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_reviewer_feedback_user
    ON public.reviewer_feedback(user_email, created_at DESC);
