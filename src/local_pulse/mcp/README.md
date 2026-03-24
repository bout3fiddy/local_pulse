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

- `localpulse.capabilities.get`
- `localpulse.search.events`
- `localpulse.events.get_summary`
- `localpulse.events.get_detail`
- `localpulse.ingest.get_directives`
- `localpulse.links.open`

`localpulse.ingest.get_directives` remains available so callers can explain Local Pulse submission quality requirements, but MCP no longer exposes any write ceremony.
