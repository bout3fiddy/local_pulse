import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { resetSettingsForTesting } from "../../../src/config/env";
import { TOOLS_LIST_PAYLOAD } from "../../../src/services/mcp/dispatcher";

const GOLDEN_DIR = join(process.cwd(), "tests", "golden", "mcp");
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
    expect({ tools: TOOLS_LIST_PAYLOAD }).toEqual(golden);
  });

  test("emits exactly three read-only catalog tools with dotted wire names", () => {
    expect(TOOLS_LIST_PAYLOAD).toHaveLength(3);
    expect(TOOLS_LIST_PAYLOAD.map((t) => t.name)).toEqual([
      "localpulse.cities.list",
      "localpulse.events.list",
      "localpulse.events.get_detail",
    ]);
  });

  test("every inputSchema and outputSchema strips $schema key", () => {
    for (const tool of TOOLS_LIST_PAYLOAD) {
      expect(tool.inputSchema).not.toHaveProperty("$schema");
      expect(tool.inputSchema.type).toBe("object");
      expect(tool.outputSchema).not.toHaveProperty("$schema");
      expect(tool.outputSchema.type).toBe("object");
    }
  });
});
