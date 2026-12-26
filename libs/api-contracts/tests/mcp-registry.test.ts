/**
 * `MCP_TOOLS` registry — drift-regression guard.
 */
import { describe, expect, it } from "bun:test";

import {
  CARD_PREVIEWS_CAP,
  CitiesListArgsSchema,
  CitiesListResultSchema,
  EVENT_DETAIL_SECTIONS,
  EVENTS_LIST_LIMIT,
  EVENTS_LIST_TIME_INTENT_VALUES,
  EventDetailArgsSchema,
  EventDetailResultSchema,
  EventsListArgsSchema,
  EventsListResultSchema,
  MCP_TOOL_LIST,
  MCP_TOOL_NAMES,
  MCP_TOOLS,
  MEDIA_PREVIEWS_CAP,
  TOOL_CITIES_LIST,
  TOOL_EVENTS_LIST,
  TOOL_EVENT_DETAIL,
} from "../src";

describe("MCP_TOOLS registry — wire names", () => {
  it("pins the three read-only catalog wire names", () => {
    expect(TOOL_CITIES_LIST).toBe("localpulse.cities.list");
    expect(TOOL_EVENTS_LIST).toBe("localpulse.events.list");
    expect(TOOL_EVENT_DETAIL).toBe("localpulse.events.get_detail");
  });

  it("MCP_TOOL_NAMES contains exactly the three dotted names", () => {
    expect([...MCP_TOOL_NAMES]).toEqual([
      "localpulse.cities.list",
      "localpulse.events.list",
      "localpulse.events.get_detail",
    ]);
  });

  it("registry keys match MCP_TOOL_NAMES one-for-one", () => {
    expect(Object.keys(MCP_TOOLS).sort()).toEqual([...MCP_TOOL_NAMES].sort());
  });

  it("MCP_TOOL_LIST iterates in cities → events → detail order", () => {
    expect(MCP_TOOL_LIST.map((s) => s.name)).toEqual([
      "localpulse.cities.list",
      "localpulse.events.list",
      "localpulse.events.get_detail",
    ]);
  });

  it("search tool is removed from the surface", () => {
    expect([...MCP_TOOL_NAMES]).not.toContain("localpulse.search.events");
  });
});

describe("MCP_TOOLS registry — schema bindings", () => {
  it("binds argsSchema and outputSchema for every tool", () => {
    expect(MCP_TOOLS[TOOL_CITIES_LIST].argsSchema).toBe(CitiesListArgsSchema);
    expect(MCP_TOOLS[TOOL_CITIES_LIST].outputSchema).toBe(CitiesListResultSchema);
    expect(MCP_TOOLS[TOOL_EVENTS_LIST].argsSchema).toBe(EventsListArgsSchema);
    expect(MCP_TOOLS[TOOL_EVENTS_LIST].outputSchema).toBe(EventsListResultSchema);
    expect(MCP_TOOLS[TOOL_EVENT_DETAIL].argsSchema).toBe(EventDetailArgsSchema);
    expect(MCP_TOOLS[TOOL_EVENT_DETAIL].outputSchema).toBe(EventDetailResultSchema);
  });

  it("events.list allows limit up to 1000 (>163) and unbounded offset", () => {
    expect(EVENTS_LIST_LIMIT.MAX).toBe(1000);
    expect(
      EventsListArgsSchema.parse({ limit: 500, offset: 2500 }),
    ).toMatchObject({ limit: 500, offset: 2500 });
  });

  it("events.list argsDoc enumerates time_intent values and limit bounds", () => {
    const spec = MCP_TOOLS[TOOL_EVENTS_LIST];
    const timeIntentLine = spec.argsDoc.find((l) => l.startsWith("time_intent"));
    expect(timeIntentLine).toBeDefined();
    for (const intent of EVENTS_LIST_TIME_INTENT_VALUES) {
      expect(timeIntentLine).toContain(intent);
    }
    const limitLine = spec.argsDoc.find((l) => l.startsWith("limit:"));
    expect(limitLine).toContain(`${EVENTS_LIST_LIMIT.MIN}-${EVENTS_LIST_LIMIT.MAX}`);
  });

  it("get_detail.sections mirrors EVENT_DETAIL_SECTIONS", () => {
    const spec = MCP_TOOLS[TOOL_EVENT_DETAIL];
    expect([...spec.sections!]).toEqual([...EVENT_DETAIL_SECTIONS]);
  });
});

describe("MCP_TOOLS registry — limits & samples", () => {
  it("events.list.previews and get_detail.media.previews match caps", () => {
    const listPreviews = MCP_TOOLS[TOOL_EVENTS_LIST].limits.find((l) =>
      l.parameter.endsWith(".previews"),
    );
    expect(listPreviews?.bound).toBe(`0-${CARD_PREVIEWS_CAP}`);
    const detailPreviews = MCP_TOOLS[TOOL_EVENT_DETAIL].limits.find((l) =>
      l.parameter.endsWith(".media.previews"),
    );
    expect(detailPreviews?.bound).toBe(`0-${MEDIA_PREVIEWS_CAP}`);
  });

  it("every limit row uses the tool's dotted wire name as the parameter prefix", () => {
    for (const spec of MCP_TOOL_LIST) {
      for (const limit of spec.limits) {
        expect(limit.parameter.startsWith(`${spec.name}.`)).toBe(true);
      }
    }
  });

  it("each tool sample passes its advertised outputSchema", () => {
    for (const spec of MCP_TOOL_LIST) {
      const sample = JSON.parse(spec.sampleResponse);
      expect(() => spec.outputSchema.parse(sample)).not.toThrow();
    }
  });
});
