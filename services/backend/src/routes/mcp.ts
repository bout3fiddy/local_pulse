/**
 * Hono router for the public `/mcp` surface.
 *
 * Ports `src/local_pulse/mcp/api/public_routes.py` and
 * `src/local_pulse/mcp/api/routes.py`:
 *   - POST /mcp          — JSON-RPC 2.0 dispatch.
 *   - GET  /mcp          — server-info (non-JSONRPC).
 *   - GET  /mcp/health   — health probe.
 *
 * MCP is public (no auth). CORS is restricted to the canonical
 * product origin `https://localpulse.nl`; preflight requests from any
 * other origin are rejected the same way the Python ASGI middleware
 * rejected them.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../app/createApp";
import {
  PROTOCOL_VERSION,
  SERVER_NAME,
  SERVER_VERSION,
  dispatchJsonRpc,
} from "../services/mcp/dispatcher";

const MCP_ALLOWED_ORIGIN = "https://localpulse.nl";

export function registerMcpRoutes(app: Hono<AppEnv>): void {
  // CORS preflight + origin gate — hardcoded to the product origin.
  app.options("/mcp", (c) => {
    const origin = c.req.header("origin") ?? "";
    if (origin !== MCP_ALLOWED_ORIGIN) {
      return c.body(null, 403);
    }
    return c.body(null, 204, {
      "Access-Control-Allow-Origin": MCP_ALLOWED_ORIGIN,
      "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
      "Access-Control-Max-Age": "600",
    });
  });

  app.post("/mcp", async (c) => {
    const rawBody = await c.req.text();
    const outcome = await dispatchJsonRpc(rawBody);
    if (outcome.kind === "notification") {
      return c.body(null, outcome.status);
    }
    return c.json(outcome.body, outcome.status as 200 | 400 | 404 | 500);
  });

  app.get("/mcp", (c) => {
    // Matches Python `mcp_transport_info` — non-JSONRPC preview.
    return c.json({
      jsonrpc: "2.0",
      name: SERVER_NAME,
      version: SERVER_VERSION,
      protocol_version: PROTOCOL_VERSION,
      methods: ["initialize", "tools/list", "tools/call"],
    });
  });

  app.get("/mcp/health", (c) => c.json({ service: "mcp", status: "ok" }));
}
