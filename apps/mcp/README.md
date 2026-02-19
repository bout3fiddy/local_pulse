# Local Pulse MCP Service

`apps/mcp` hosts the Local Pulse MCP Streamable HTTP service.

## Endpoints

- `GET /health` - health check
- `GET /mcp` - transport metadata
- `POST /mcp` - JSON-RPC methods: `initialize`, `tools/list`, `tools/call`

## Auth Model (v1)

- Read tools: public
- Write tools: bearer token (`lp_mcp_<token_id>_<secret>`) with `write` scope

Tokens are created through the website-authenticated frontend endpoint:

- `POST /api/mcp/tokens`

## Tooling

Implemented v1 tools:

- `lp.capabilities.get`
- `lp.search.events`
- `lp.events.get_summary`
- `lp.events.get_detail`
- `lp.ingest.get_directives`
- `lp.drafts.list`
- `lp.drafts.get`
- `lp.drafts.create_from_input`
- `lp.drafts.update`
- `lp.media.create_upload_session`
- `lp.media.commit_upload`
- `lp.drafts.attach_media`
- `lp.drafts.save`
- `lp.ingest.generate_embedding`
- `lp.ingest.validate_vision_result`
- `lp.ingest.apply_draft`
- `lp.ingest.get_run_status`
- `lp.links.open`
