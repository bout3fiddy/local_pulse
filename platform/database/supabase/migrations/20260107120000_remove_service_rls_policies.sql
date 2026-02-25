-- Remove permissive service policies; rely on service_role bypass + revoke client writes.

BEGIN;

-- Drop service policies (service_role bypasses RLS so these are unnecessary).
DROP POLICY IF EXISTS "Service can insert posters" ON posters;
DROP POLICY IF EXISTS "Service can update posters" ON posters;
DROP POLICY IF EXISTS "Service can view all posters" ON posters;

DROP POLICY IF EXISTS "Service can insert events" ON events;
DROP POLICY IF EXISTS "Service can update events" ON events;

DROP POLICY IF EXISTS "Service can insert entities" ON entities;
DROP POLICY IF EXISTS "Service can update entities" ON entities;

DROP POLICY IF EXISTS "Service can insert vision_analysis" ON vision_analysis;
DROP POLICY IF EXISTS "Service can update vision_analysis" ON vision_analysis;

DROP POLICY IF EXISTS "Service can insert metrics" ON api_call_metrics;
DROP POLICY IF EXISTS "Service can view metrics" ON api_call_metrics;

DROP POLICY IF EXISTS "Service can insert poster_costs" ON poster_costs;
DROP POLICY IF EXISTS "Service can update poster_costs" ON poster_costs;
DROP POLICY IF EXISTS "Service can view poster_costs" ON poster_costs;

DROP POLICY IF EXISTS "Service can manage entity_cache" ON entity_cache;
DROP POLICY IF EXISTS "Service can manage event_types" ON event_types_registry;

DROP POLICY IF EXISTS "Service can insert poster_drafts" ON poster_drafts;
DROP POLICY IF EXISTS "Service can update poster_drafts" ON poster_drafts;
DROP POLICY IF EXISTS "Service can select poster_drafts" ON poster_drafts;
DROP POLICY IF EXISTS "Service can delete poster_drafts" ON poster_drafts;

-- Prevent client-side writes; service_role bypasses RLS and retains full access.
REVOKE INSERT, UPDATE, DELETE ON posters FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON events FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON entities FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON vision_analysis FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON api_call_metrics FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON poster_costs FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON entity_cache FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON event_types_registry FROM anon, authenticated;

COMMIT;
