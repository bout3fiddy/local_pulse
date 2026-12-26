import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import {
  TOOL_CITIES_LIST,
  TOOL_EVENTS_LIST,
  TOOL_EVENT_DETAIL,
} from "@localpulse/api-contracts";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import {
  buildMcpServerCard,
  registerMcpServerCardRoute,
} from "../../../../src/routes/seo/well-known/mcp-server-card";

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
  test("includes serverInfo, protocolVersion, transport, capabilities, and 3 catalog tools", () => {
    const card = buildMcpServerCard("https://localpulse.nl");
    expect(card.serverInfo.name).toBe("local-pulse-mcp");
    expect(card.protocolVersion).toBe("2025-03-26");
    expect(card.transport).toEqual({
      type: "streamable-http",
      url: "https://localpulse.nl/mcp",
    });
    expect(card.capabilities.tools.listChanged).toBe(false);
    expect(card.tools.map((t) => t.name)).toEqual([
      TOOL_CITIES_LIST,
      TOOL_EVENTS_LIST,
      TOOL_EVENT_DETAIL,
    ]);
    for (const tool of card.tools) {
      expect(tool.description.length).toBeGreaterThan(0);
      expect((tool.inputSchema as { type?: string }).type).toBe("object");
      expect((tool.outputSchema as { type?: string }).type).toBe("object");
    }
  });
});

describe("GET /.well-known/mcp/server-card.json", () => {
  test("serves JSON 200 with the MCP Server Card", async () => {
    const app = new Hono<AppEnv>();
    registerMcpServerCardRoute(app);
    const res = await app.request("/.well-known/mcp/server-card.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    const body = (await res.json()) as { tools: unknown[] };
    expect(body.tools).toHaveLength(3);
  });
});
