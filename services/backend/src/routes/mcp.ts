/**
 * Hono router for the public `/mcp` surface.
 *
 * Endpoints:
 *   - POST /mcp          — JSON-RPC 2.0 dispatch.
 *   - GET  /mcp          — 405 with server info; there is no SSE stream.
 *   - GET  /mcp/health   — health probe.
 *
 * MCP is public (no auth). CORS is restricted to the canonical
 * product origin `https://localpulse.nl`.
 */

import type { Hono, MiddlewareHandler } from "hono";

import type { AppEnv } from "../app/createApp";
import { recordAgentSurface } from "../services/counts/record";
import {
  PROTOCOL_VERSION,
  SERVER_NAME,
  SERVER_VERSION,
  dispatchJsonRpc,
} from "../services/mcp/dispatcher";

const MCP_ALLOWED_ORIGIN = "https://localpulse.nl";

/**
 * Intercept every `/mcp*` request so the origin gate runs independently
 * of the global CORS allow-list. The global `corsMiddleware` explicitly
 * skips `/mcp` paths, and this middleware then:
 *
 *   - Handles CORS preflight (OPTIONS + `Access-Control-Request-Method`):
 *     rejects non-canonical origins with 403, returns 204 + CORS headers
 *     for the canonical origin.
 *   - Tags successful browser responses (POST/GET) with
 *     `Access-Control-Allow-Origin` + `Vary: Origin` when the caller's
 *     origin matches. Non-browser clients (no `Origin` header) are
 *     unaffected.
 */
function mcpOriginGate(): MiddlewareHandler {
  return async (c, next) => {
    const origin = c.req.header("origin") ?? "";
    const isPreflight =
      c.req.method === "OPTIONS" &&
      Boolean(c.req.header("access-control-request-method"));

    if (isPreflight) {
      if (origin !== MCP_ALLOWED_ORIGIN) {
        return c.body(null, 403);
      }
      return c.body(null, 204, {
        "Access-Control-Allow-Origin": MCP_ALLOWED_ORIGIN,
        Vary: "Origin",
        "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
        "Access-Control-Max-Age": "600",
      });
    }

    if (c.req.method === "OPTIONS") {
      // Non-preflight OPTIONS (no Access-Control-Request-Method): treat
      // the same as a preflight for the disallowed-origin branch so the
      // canonical-origin gate remains the single source of truth.
      if (origin && origin !== MCP_ALLOWED_ORIGIN) {
        return c.body(null, 403);
      }
    }

    await next();

    // Tag responses to browser clients from the allowed origin so the
    // browser accepts the body. Non-browser clients receive unchanged
    // responses.
    if (origin === MCP_ALLOWED_ORIGIN) {
      c.res.headers.set("Access-Control-Allow-Origin", MCP_ALLOWED_ORIGIN);
      c.res.headers.append("Vary", "Origin");
    }
  };
}

export function registerMcpRoutes(app: Hono<AppEnv>): void {
  // Mount origin gate on both `/mcp` and `/mcp/*` so it runs for every
  // HTTP method (OPTIONS / GET / POST) and the `/mcp/health` probe.
  app.use("/mcp", mcpOriginGate());
  app.use("/mcp/*", mcpOriginGate());

  app.post("/mcp", async (c) => {
    recordAgentSurface("mcp");
    const rawBody = await c.req.text();
    const outcome = await dispatchJsonRpc(rawBody);
    if (outcome.kind === "notification") {
      return c.body(null, outcome.status);
    }
    return c.json(outcome.body, outcome.status as 200 | 400 | 404 | 500);
  });

  app.get("/mcp", (c) => {
    // The transport spec asks for 405 when a server offers no SSE stream. A 200
    // reads as a dropped stream, and clients reconnect about once a second for
    // as long as they are open. The body still tells a human what this is.
    c.header("Allow", "POST, OPTIONS");
    return c.json({
      jsonrpc: "2.0",
      name: SERVER_NAME,
      version: SERVER_VERSION,
      protocol_version: PROTOCOL_VERSION,
      methods: ["initialize", "tools/list", "tools/call"],
    }, 405);
  });

  app.get("/mcp/health", (c) => c.json({ service: "mcp", status: "ok" }));
}
