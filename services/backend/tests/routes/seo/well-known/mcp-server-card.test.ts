/**
 * MCP Server Card (SEP-1649) — route + builder tests.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import {
  buildMcpServerCard,
  registerMcpServerCardRoute,
} from "../../../../src/routes/seo/well-known/mcp-server-card";
import {
  TOOL_EVENT_DETAIL,
  TOOL_SEARCH_EVENTS,
} from "@localpulse/api-contracts";

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    APP_NAME: "Local Pulse",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "https://localpulse.nl",
  });
});

afterEach(() => {
  setEnv({
    ENVIRONMENT: undefined,
    LOCAL_MODE: undefined,
    APP_NAME: undefined,
    OBSERVABILITY_PROVIDER: undefined,
    SITE_URL: undefined,
  });
});

describe("buildMcpServerCard", () => {
  test("includes serverInfo, protocolVersion, transport, capabilities, tools", () => {
    const card = buildMcpServerCard("https://localpulse.nl");
    expect(card.serverInfo.name).toBe("local-pulse-mcp");
    expect(card.serverInfo.version).toMatch(/^\d+\.\d+\.\d+$/);
    expect(card.protocolVersion).toBe("2025-03-26");
    expect(card.transport).toEqual({
      type: "streamable-http",
      url: "https://localpulse.nl/mcp",
    });
    expect(card.capabilities.tools.listChanged).toBe(false);
    expect(card.tools.length).toBe(2);
    const toolNames = card.tools.map((t) => t.name);
    expect(toolNames).toContain(TOOL_SEARCH_EVENTS);
    expect(toolNames).toContain(TOOL_EVENT_DETAIL);
    expect(toolNames).not.toContain("localpulse.events.get_summary");
    for (const tool of card.tools) {
      expect(tool.description.length).toBeGreaterThan(0);
      // Server-card tool entries embed inputSchema AND outputSchema (mirrors tools/list).
      expect(tool.inputSchema).toBeDefined();
      expect(typeof tool.inputSchema).toBe("object");
      expect((tool.inputSchema as { type?: string }).type).toBe("object");
      expect(tool.outputSchema).toBeDefined();
      expect((tool.outputSchema as { type?: string }).type).toBe("object");
    }
  });

  test("transport url respects SITE_URL", () => {
    const card = buildMcpServerCard("https://staging.localpulse.nl");
    expect(card.transport.url).toBe("https://staging.localpulse.nl/mcp");
  });
});

describe("GET /.well-known/mcp/server-card.json", () => {
  test("serves JSON 200 with the MCP Server Card", async () => {
    const app = new Hono<AppEnv>();
    registerMcpServerCardRoute(app);
    const res = await app.request("/.well-known/mcp/server-card.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    expect(res.headers.get("Cache-Control")).toContain("max-age=");
    const body = (await res.json()) as Record<string, unknown>;
    expect(body).toMatchObject({
      serverInfo: { name: "local-pulse-mcp" },
      protocolVersion: "2025-03-26",
      transport: { type: "streamable-http", url: "https://localpulse.nl/mcp" },
    });
    expect(Array.isArray(body.tools)).toBe(true);
  });
});
