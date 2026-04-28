/**
 * Pins the zod-to-json-schema output for each MCP tool.
 *
 * These snapshots are **load-bearing**: any change to an input schema in
 * `@localpulse/api-contracts/mcp/tools` or to the conversion options in
 * `@localpulse/api-contracts/schema` flips the wire contract. A separate
 * pass replays these against Python Pydantic-generated goldens.
 */
import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { resetSettingsForTesting } from "../../../src/config/env";
import { TOOLS_LIST_PAYLOAD } from "../../../src/services/mcp/dispatcher";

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
    const goldenPath = join(GOLDEN_DIR, "tools-list.json");
    const golden = JSON.parse(readFileSync(goldenPath, "utf8"));
    // The frozen, readonly typing of TOOLS_LIST_PAYLOAD compares equal to a
    // plain object via toEqual (Bun walks value-equality).
    expect({ tools: TOOLS_LIST_PAYLOAD }).toEqual(golden);
  });

  test("emits exactly two tools with dotted wire names", () => {
    expect(TOOLS_LIST_PAYLOAD).toHaveLength(2);
    expect(TOOLS_LIST_PAYLOAD.map((t) => t.name)).toEqual([
      "localpulse.search.events",
      "localpulse.events.get_detail",
    ]);
  });

  test("every inputSchema strips $schema key", () => {
    for (const tool of TOOLS_LIST_PAYLOAD) {
      expect(tool.inputSchema).not.toHaveProperty("$schema");
      expect(tool.inputSchema.type).toBe("object");
    }
  });

  test("every tool advertises outputSchema as JSON Schema", () => {
    for (const tool of TOOLS_LIST_PAYLOAD) {
      expect(tool.outputSchema).not.toHaveProperty("$schema");
      expect(tool.outputSchema.type).toBe("object");
    }
  });
});
