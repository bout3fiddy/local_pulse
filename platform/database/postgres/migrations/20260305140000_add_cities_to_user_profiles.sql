-- Add cities column to user_profiles for storing user city preferences.
-- Previously stored in Supabase Auth user_metadata; now moved to the
-- application database as part of the WorkOS auth migration.

ALTER TABLE public.user_profiles
    ADD COLUMN IF NOT EXISTS cities JSONB DEFAULT '[]'::jsonb;
