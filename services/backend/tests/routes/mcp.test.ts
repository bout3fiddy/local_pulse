/**
 * Integration tests for the Hono /mcp router. Verifies:
 *   - POST /mcp dispatches JSON-RPC and returns byte-equal envelopes.
 *   - GET  /mcp answers 405 with server info.
 *   - GET  /mcp/health returns the `{service,status:"ok"}` probe.
 *   - OPTIONS /mcp from disallowed origin → 403.
 *   - OPTIONS /mcp from localpulse.nl → 204 CORS headers.
 */
import { afterAll, beforeAll, describe, expect, mock, test } from "bun:test";
import { Hono } from "hono";

import { resetSettingsForTesting } from "../../src/config/env";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.SITE_URL = "https://localpulse.nl";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

mock.module("../../src/db/pool", () => ({
  getPool: () => ({}),
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

mock.module("../../src/services/events/read-service", () => ({
  searchEvents: async () => [],
  getEventDetail: async () => null,
  getEventSummary: async () => null,
  getEventBySlug: async () => null,
  getEventsBatch: async () => ({}),
}));

const { registerMcpRoutes } = await import("../../src/routes/mcp");

function buildApp(): Hono<never> {
  const app = new Hono<never>();
  registerMcpRoutes(app as unknown as Parameters<typeof registerMcpRoutes>[0]);
  return app;
}

describe("GET /mcp", () => {
  // A 200 here makes MCP clients reconnect about once a second, forever.
  test("answers 405 so clients stop asking for a stream", async () => {
    const res = await buildApp().request("/mcp");
    expect(res.status).toBe(405);
    expect(res.headers.get("Allow")).toBe("POST, OPTIONS");
    const body = (await res.json()) as {
      jsonrpc: string;
      name: string;
      version: string;
      protocol_version: string;
      methods: string[];
    };
    expect(body.jsonrpc).toBe("2.0");
    expect(body.name).toBe("local-pulse-mcp");
    expect(body.protocol_version).toBe("2025-03-26");
    expect(body.methods).toEqual(["initialize", "tools/list", "tools/call"]);
  });
});

describe("GET /mcp/health", () => {
  test("returns ok probe", async () => {
    const res = await buildApp().request("/mcp/health");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ service: "mcp", status: "ok" });
  });
});

describe("POST /mcp", () => {
  test("dispatches initialize and returns byte-ordered envelope", async () => {
    const res = await buildApp().request("/mcp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize" }),
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      jsonrpc: string;
      id: number;
      result: {
        protocolVersion: string;
        serverInfo: { name: string; version: string };
      };
    };
    expect(body.jsonrpc).toBe("2.0");
    expect(body.id).toBe(1);
    expect(body.result.protocolVersion).toBe("2025-03-26");
  });

  test("returns 202 with empty body on notifications/*", async () => {
    const res = await buildApp().request("/mcp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        jsonrpc: "2.0",
        method: "notifications/initialized",
      }),
    });
    expect(res.status).toBe(202);
    // Hono c.body(null) yields empty body.
    const text = await res.text();
    expect(text).toBe("");
  });

  test("malformed JSON → -32700 with null id", async () => {
    const res = await buildApp().request("/mcp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{not json",
    });
    expect(res.status).toBe(400);
    const body = (await res.json()) as {
      id: null;
      error: { code: number; message: string };
    };
    expect(body.id).toBeNull();
    expect(body.error.code).toBe(-32700);
  });
});

describe("OPTIONS /mcp (CORS gate)", () => {
  test("disallowed origin preflight → 403", async () => {
    const res = await buildApp().request("/mcp", {
      method: "OPTIONS",
      headers: {
        origin: "https://evil.example",
        "access-control-request-method": "POST",
      },
    });
    expect(res.status).toBe(403);
  });

  test("localpulse.nl preflight → 204 with CORS headers", async () => {
    const res = await buildApp().request("/mcp", {
      method: "OPTIONS",
      headers: {
        origin: "https://localpulse.nl",
        "access-control-request-method": "POST",
      },
    });
    expect(res.status).toBe(204);
    expect(res.headers.get("Access-Control-Allow-Origin")).toBe(
      "https://localpulse.nl",
    );
    expect(res.headers.get("Access-Control-Allow-Methods")).toContain("POST");
  });

  // Regression: a POST response must also carry Access-Control-Allow-
  // Origin so the browser accepts the body after a successful preflight.
  test("POST from localpulse.nl tags the response with AC-Allow-Origin", async () => {
    const res = await buildApp().request("/mcp", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        origin: "https://localpulse.nl",
      },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize" }),
    });
    expect(res.status).toBe(200);
    expect(res.headers.get("Access-Control-Allow-Origin")).toBe(
      "https://localpulse.nl",
    );
    expect(res.headers.get("Vary")).toContain("Origin");
  });

  test("POST from disallowed origin does not expose CORS headers", async () => {
    const res = await buildApp().request("/mcp", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        origin: "https://evil.example",
      },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize" }),
    });
    expect(res.headers.get("Access-Control-Allow-Origin")).toBeNull();
  });

  // Regression: the global CORS middleware is mounted on `*`, so it
  // must skip /mcp to keep the hardcoded origin gate authoritative.
  // If `CORS_ORIGINS` is unset, hono's cors() falls back to "*" and
  // would 204 any origin on OPTIONS /mcp preflight if the global
  // middleware ran first.
  test("global CORS cannot bypass the /mcp origin gate", async () => {
    const { corsMiddleware } = await import("../../src/middleware/security");
    const app = new Hono<never>();
    app.use("*", corsMiddleware());
    registerMcpRoutes(app as unknown as Parameters<typeof registerMcpRoutes>[0]);
    const res = await app.request("/mcp", {
      method: "OPTIONS",
      headers: {
        origin: "https://evil.example",
        "access-control-request-method": "POST",
      },
    });
    expect(res.status).toBe(403);
  });
});
