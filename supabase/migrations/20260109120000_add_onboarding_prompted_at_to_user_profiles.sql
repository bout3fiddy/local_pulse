-- Add onboarding prompt tracking timestamp for user profiles
ALTER TABLE user_profiles
ADD COLUMN IF NOT EXISTS onboarding_prompted_at TIMESTAMPTZ;

COMMENT ON COLUMN user_profiles.onboarding_prompted_at IS 'Timestamp when onboarding modal was first shown';
