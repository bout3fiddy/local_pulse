-- Drop the redundant location column from events.
-- Venue information is available via search_blob (venue_name, venue_city)
-- and posters.location_hint.
ALTER TABLE events DROP COLUMN IF EXISTS location;
