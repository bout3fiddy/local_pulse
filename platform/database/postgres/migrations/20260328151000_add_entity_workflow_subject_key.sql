-- Add stable workflow identity for graph-backed entity publication.

ALTER TABLE public.entities
    ADD COLUMN IF NOT EXISTS workflow_subject_key TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS idx_entities_poster_workflow_subject_key
    ON public.entities (poster_id, workflow_subject_key)
    WHERE workflow_subject_key IS NOT NULL;
