-- Add event_type column to events table for PublishService writes.
ALTER TABLE events ADD COLUMN IF NOT EXISTS event_type TEXT;
