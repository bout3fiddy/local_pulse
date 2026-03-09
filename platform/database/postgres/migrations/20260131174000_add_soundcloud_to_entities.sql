ALTER TABLE public.entities
  ADD COLUMN IF NOT EXISTS soundcloud JSONB DEFAULT '{}'::jsonb;
