/**
 * Pins the zod-to-json-schema output for each MCP tool.
 *
 * These snapshots are **load-bearing**: any change to an input schema in
 * `@localpulse/api-contracts/mcp/tools` or to the conversion options in
 * `services/mcp/schema-export.ts` flips the wire contract. WP-13
 * replays these against Python Pydantic-generated goldens.
 */
import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { resetSettingsForTesting } from "../../../src/config/env";
import { toolsListPayload } from "../../../src/services/mcp/dispatcher";

const GOLDEN_DIR = join(
  process.cwd(),
  "tests",
  "golden",
  "mcp",
);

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

describe("tools/list payload", () => {
  test("matches pinned golden (tools-list.json)", () => {
    const actual = { tools: toolsListPayload() };
    const goldenPath = join(GOLDEN_DIR, "tools-list.json");
    const golden = JSON.parse(readFileSync(goldenPath, "utf8"));
    expect(actual).toEqual(golden);
  });

  test("emits exactly three tools with dotted Python names", () => {
    const tools = toolsListPayload();
    expect(tools).toHaveLength(3);
    expect(tools.map((t) => t.name)).toEqual([
      "localpulse.search.events",
      "localpulse.events.get_summary",
      "localpulse.events.get_detail",
    ]);
  });

  test("every inputSchema strips $schema key", () => {
    for (const tool of toolsListPayload()) {
      expect(tool.inputSchema).not.toHaveProperty("$schema");
      expect(tool.inputSchema.type).toBe("object");
    }
  });
});
