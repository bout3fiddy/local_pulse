# Local Pulse MCP Service

`src/local_pulse/mcp` hosts the Local Pulse MCP Streamable HTTP service.

## Endpoints

- `GET /health` - health check
- `GET /mcp` - transport metadata
- `POST /mcp` - JSON-RPC methods: `initialize`, `tools/list`, `tools/call`

## Auth Model

- All MCP tools are public and read-only.
- Event submission and authenticated polling live in the `localpulse` CLI, not the MCP transport.

## Tooling

Implemented tools:

- `lp.capabilities.get`
- `lp.search.events`
- `lp.events.get_summary`
- `lp.events.get_detail`
- `lp.ingest.get_directives`
- `lp.links.open`

`lp.ingest.get_directives` remains available so callers can explain Local Pulse submission quality requirements, but MCP no longer exposes any write ceremony.
