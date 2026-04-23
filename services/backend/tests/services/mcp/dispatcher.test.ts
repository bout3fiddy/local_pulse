/**
 * Dispatcher-level tests — envelope parse + method dispatch without any
 * Postgres/tool side effects. Covers:
 *   - initialize echoes protocolVersion + server info.
 *   - malformed JSON → -32700.
 *   - unknown method → -32601.
 *   - notifications/* → 202 no body.
 *   - ping → `{}`.
 */
import { afterAll, beforeAll, describe, expect, mock, test } from "bun:test";

import { resetSettingsForTesting } from "../../../src/config/env";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

mock.module("../../../src/db/pool", () => ({
  getPool: () => ({}),
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

// Import *after* mocks so the dispatcher sees the stub pool.
const { dispatchJsonRpc } = await import(
  "../../../src/services/mcp/dispatcher"
);

describe("dispatcher / envelope parsing", () => {
  test("malformed JSON surfaces -32700 parse error", async () => {
    const outcome = await dispatchJsonRpc("not json at all");
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    expect(outcome.status).toBe(400);
    const body = outcome.body as { id: unknown; error: { code: number; message: string } };
    expect(body.id).toBeNull();
    expect(body.error.code).toBe(-32700);
    expect(body.error.message).toBe("Parse error");
  });

  test("envelope missing jsonrpc → -32600 invalid request", async () => {
    const outcome = await dispatchJsonRpc(
      JSON.stringify({ id: 1, method: "ping" }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as { id: unknown; error: { code: number } };
    expect(body.error.code).toBe(-32600);
  });
});

describe("dispatcher / standard methods", () => {
  test("initialize echoes protocolVersion and serverInfo", async () => {
    const outcome = await dispatchJsonRpc(
      JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize" }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    expect(outcome.status).toBe(200);
    const body = outcome.body as {
      id: number;
      result: {
        protocolVersion: string;
        serverInfo: { name: string; version: string };
        capabilities: { tools: { listChanged: boolean } };
      };
    };
    expect(body.id).toBe(1);
    expect(body.result.protocolVersion).toBe("2025-03-26");
    expect(body.result.serverInfo.name).toBe("local-pulse-mcp");
    expect(body.result.capabilities.tools.listChanged).toBe(false);
  });

  test("ping returns empty result object", async () => {
    const outcome = await dispatchJsonRpc(
      JSON.stringify({ jsonrpc: "2.0", id: 2, method: "ping" }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as { result: Record<string, unknown> };
    expect(body.result).toEqual({});
  });

  test("tools/list returns two tools with outputSchema", async () => {
    const outcome = await dispatchJsonRpc(
      JSON.stringify({ jsonrpc: "2.0", id: 3, method: "tools/list" }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as {
      result: {
        tools: Array<{
          name: string;
          inputSchema: Record<string, unknown>;
          outputSchema: Record<string, unknown>;
        }>;
      };
    };
    expect(body.result.tools.map((t) => t.name)).toEqual([
      "localpulse.search.events",
      "localpulse.events.get_detail",
    ]);
    for (const tool of body.result.tools) {
      expect(tool.outputSchema).toBeDefined();
      expect(tool.outputSchema.type).toBe("object");
    }
  });

  test("unknown method surfaces -32601", async () => {
    const outcome = await dispatchJsonRpc(
      JSON.stringify({ jsonrpc: "2.0", id: 4, method: "bogus/method" }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as {
      error: { code: number; message: string };
    };
    expect(body.error.code).toBe(-32601);
    expect(body.error.message).toBe("Unknown method: bogus/method");
  });
});

describe("dispatcher / notifications", () => {
  test("notifications/initialized → 202 no body", async () => {
    const outcome = await dispatchJsonRpc(
      JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }),
    );
    expect(outcome.kind).toBe("notification");
    if (outcome.kind !== "notification") return;
    expect(outcome.status).toBe(202);
  });

  test("bare 'initialized' method also → 202 (compat)", async () => {
    const outcome = await dispatchJsonRpc(
      JSON.stringify({ jsonrpc: "2.0", method: "initialized" }),
    );
    expect(outcome.kind).toBe("notification");
    if (outcome.kind !== "notification") return;
    expect(outcome.status).toBe(202);
  });

  test("notifications/cancel → 202", async () => {
    const outcome = await dispatchJsonRpc(
      JSON.stringify({ jsonrpc: "2.0", method: "notifications/cancel" }),
    );
    expect(outcome.kind).toBe("notification");
    if (outcome.kind !== "notification") return;
    expect(outcome.status).toBe(202);
  });
});
