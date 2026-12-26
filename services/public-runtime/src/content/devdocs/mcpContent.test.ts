import { describe, expect, it } from "vitest";
import {
  EVENT_DETAIL_SECTIONS,
  EVENTS_LIST_LIMIT,
  EVENTS_LIST_TIME_INTENT_VALUES,
  MCP_TOOL_LIST,
  TOOL_CITIES_LIST,
  TOOL_EVENT_DETAIL,
  TOOL_EVENTS_LIST,
} from "@localpulse/api-contracts";
import { LIMIT_ROWS, TOOL_DOCS } from "./mcpContent";

describe("TOOL_DOCS ↔ MCP_TOOLS drift", () => {
  it("renders one ToolDoc per registry entry in the same order", () => {
    expect(TOOL_DOCS.map((d) => d.name)).toEqual(
      MCP_TOOL_LIST.map((s) => s.name),
    );
  });

  it("advertises the three read-only catalog tools", () => {
    expect(TOOL_DOCS.map((d) => d.name)).toEqual([
      TOOL_CITIES_LIST,
      TOOL_EVENTS_LIST,
      TOOL_EVENT_DETAIL,
    ]);
  });

  it("events.list arguments advertise EVENTS_LIST_TIME_INTENT_VALUES", () => {
    const doc = TOOL_DOCS.find((d) => d.name === TOOL_EVENTS_LIST)!;
    const timeIntentLine = doc.arguments.find((a) =>
      a.startsWith("time_intent"),
    );
    expect(timeIntentLine).toBeDefined();
    for (const intent of EVENTS_LIST_TIME_INTENT_VALUES) {
      expect(timeIntentLine).toContain(intent);
    }
  });

  it("get_detail arguments enumerate EVENT_DETAIL_SECTIONS", () => {
    const doc = TOOL_DOCS.find((d) => d.name === TOOL_EVENT_DETAIL)!;
    const sectionsLine = doc.arguments.find((a) => a.startsWith("sections:"));
    expect(sectionsLine).toBeDefined();
    for (const section of EVENT_DETAIL_SECTIONS) {
      expect(sectionsLine).toContain(section);
    }
  });
});

describe("LIMIT_ROWS ↔ MCP_TOOLS drift", () => {
  it("matches every tool limit in registry order", () => {
    const expected = MCP_TOOL_LIST.flatMap((s) => s.limits);
    expect([...LIMIT_ROWS]).toEqual([...expected]);
  });

  it("events.list.limit bound follows EVENTS_LIST_LIMIT", () => {
    const row = LIMIT_ROWS.find(
      (r) => r.parameter === `${TOOL_EVENTS_LIST}.limit`,
    );
    expect(row!.bound).toBe(`${EVENTS_LIST_LIMIT.MIN}-${EVENTS_LIST_LIMIT.MAX}`);
  });
});
