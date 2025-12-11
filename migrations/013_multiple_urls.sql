-- Migration: Add support for multiple user-provided URLs
-- Changes user_provided_url (single TEXT) to user_provided_urls (TEXT array)

-- Add new column for multiple URLs
ALTER TABLE posters ADD COLUMN IF NOT EXISTS user_provided_urls TEXT[];

-- Migrate existing data from single URL to array
UPDATE posters 
SET user_provided_urls = ARRAY[user_provided_url] 
WHERE user_provided_url IS NOT NULL 
  AND user_provided_urls IS NULL
  AND user_provided_url != '';

-- Note: We keep the old user_provided_url column for now to maintain backward compatibility
-- It can be dropped in a future migration after verifying all code paths use user_provided_urls
