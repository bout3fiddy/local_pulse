-- Harden MCP persistence tables behind RLS.
-- No explicit policies are added here; direct anon/auth access stays denied,
-- while service_role-based backend paths continue to function.

ALTER TABLE IF EXISTS public.mcp_api_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.mcp_upload_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.mcp_ingest_runs ENABLE ROW LEVEL SECURITY;
