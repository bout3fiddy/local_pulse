/**
 * `MCP_TOOLS` registry — drift-regression guard.
 *
 * Pins wire names, schema alignment, and the invariants consumers (backend
 * dispatcher, frontend devdocs, skill-body renderer) depend on.
 */
import { describe, expect, it } from "bun:test";

import {
  CARD_PREVIEWS_CAP,
  EVENT_DETAIL_SECTIONS,
  EventDetailArgsSchema,
  EventDetailResultSchema,
  MCP_TOOL_LIST,
  MCP_TOOL_NAMES,
  MCP_TOOLS,
  MEDIA_PREVIEWS_CAP,
  SEARCH_CURSOR,
  SEARCH_LIMIT,
  SEARCH_TIME_INTENT_VALUES,
  SearchEventsArgsSchema,
  SearchEventsResultSchema,
  TOOL_EVENT_DETAIL,
  TOOL_SEARCH_EVENTS,
} from "../src";

describe("MCP_TOOLS registry — wire names", () => {
  it("pins the two dotted wire names external agents rely on", () => {
    expect(TOOL_SEARCH_EVENTS).toBe("localpulse.search.events");
    expect(TOOL_EVENT_DETAIL).toBe("localpulse.events.get_detail");
  });

  it("MCP_TOOL_NAMES contains exactly the two dotted names", () => {
    expect([...MCP_TOOL_NAMES]).toEqual([
      "localpulse.search.events",
      "localpulse.events.get_detail",
    ]);
  });

  it("registry keys match MCP_TOOL_NAMES one-for-one", () => {
    expect(Object.keys(MCP_TOOLS).sort()).toEqual([...MCP_TOOL_NAMES].sort());
  });

  it("MCP_TOOL_LIST iterates in search → detail order", () => {
    expect(MCP_TOOL_LIST.map((s) => s.name)).toEqual([
      "localpulse.search.events",
      "localpulse.events.get_detail",
    ]);
  });

  it("never re-introduces undotted constants", () => {
    for (const name of MCP_TOOL_NAMES) {
      expect(name).toContain(".");
      expect(name.startsWith("localpulse.")).toBe(true);
    }
  });

  it("get_summary is removed from the surface", () => {
    expect([...MCP_TOOL_NAMES]).not.toContain("localpulse.events.get_summary");
  });
});

describe("MCP_TOOLS registry — schema bindings", () => {
  it("SearchEventsArgsSchema is bound to localpulse.search.events", () => {
    expect(MCP_TOOLS[TOOL_SEARCH_EVENTS]!.argsSchema).toBe(SearchEventsArgsSchema);
  });

  it("EventDetailArgsSchema is bound to localpulse.events.get_detail", () => {
    expect(MCP_TOOLS[TOOL_EVENT_DETAIL]!.argsSchema).toBe(EventDetailArgsSchema);
  });

  it("SearchEventsResultSchema is advertised as the output contract", () => {
    expect(MCP_TOOLS[TOOL_SEARCH_EVENTS]!.outputSchema).toBe(
      SearchEventsResultSchema,
    );
  });

  it("EventDetailResultSchema is advertised as the output contract", () => {
    expect(MCP_TOOLS[TOOL_EVENT_DETAIL]!.outputSchema).toBe(
      EventDetailResultSchema,
    );
  });

  it("get_detail.sections mirrors EVENT_DETAIL_SECTIONS exactly", () => {
    const spec = MCP_TOOLS[TOOL_EVENT_DETAIL]!;
    expect(spec.sections).toBeDefined();
    expect([...spec.sections!]).toEqual([...EVENT_DETAIL_SECTIONS]);
    expect(spec.sections!.length).toBe(4);
  });

  it("EVENT_DETAIL_SECTIONS drops poster and adds entities", () => {
    expect([...EVENT_DETAIL_SECTIONS]).toEqual([
      "event",
      "entities",
      "media",
      "links",
    ]);
  });

  it("search.events argsDoc renders exactly the time_intent enum (no upcoming)", () => {
    const spec = MCP_TOOLS[TOOL_SEARCH_EVENTS]!;
    const timeIntentLine = spec.argsDoc.find((l) => l.startsWith("time_intent"));
    expect(timeIntentLine).toBeDefined();
    for (const intent of SEARCH_TIME_INTENT_VALUES) {
      expect(timeIntentLine).toContain(intent);
    }
    // The schema rejects `upcoming` — devdocs must not advertise it.
    expect(timeIntentLine).not.toContain("upcoming");
  });

  it("search.events argsDoc numeric bounds match SEARCH_LIMIT / SEARCH_CURSOR", () => {
    const spec = MCP_TOOLS[TOOL_SEARCH_EVENTS]!;
    const limitLine = spec.argsDoc.find((l) => l.startsWith("limit:"));
    const cursorLine = spec.argsDoc.find((l) => l.startsWith("cursor:"));
    expect(limitLine).toContain(`${SEARCH_LIMIT.MIN}-${SEARCH_LIMIT.MAX}`);
    expect(cursorLine).toContain(`${SEARCH_CURSOR.MIN}-${SEARCH_CURSOR.MAX}`);
  });

  it("get_detail argsDoc enumerates exactly the schema sections", () => {
    const spec = MCP_TOOLS[TOOL_EVENT_DETAIL]!;
    const sectionsLine = spec.argsDoc.find((l) => l.startsWith("sections:"));
    expect(sectionsLine).toBeDefined();
    for (const section of EVENT_DETAIL_SECTIONS) {
      expect(sectionsLine).toContain(section);
    }
    // Dropped section names must not reappear in docs.
    expect(sectionsLine).not.toContain("poster");
    expect(sectionsLine).not.toContain("performers");
    expect(sectionsLine).not.toContain("pulse_script");
  });
});

describe("MCP_TOOLS registry — limits", () => {
  it("get_detail.sections limit bound matches the enum size", () => {
    const spec = MCP_TOOLS[TOOL_EVENT_DETAIL]!;
    const sectionsLimit = spec.limits.find((l) =>
      l.parameter.endsWith(".sections"),
    );
    expect(sectionsLimit).toBeDefined();
    expect(sectionsLimit!.bound).toBe(`1-${EVENT_DETAIL_SECTIONS.length}`);
  });

  it("search.events.limit bound matches SEARCH_LIMIT", () => {
    const spec = MCP_TOOLS[TOOL_SEARCH_EVENTS]!;
    const limit = spec.limits.find((l) => l.parameter.endsWith(".limit"));
    expect(limit!.bound).toBe(`${SEARCH_LIMIT.MIN}-${SEARCH_LIMIT.MAX}`);
  });

  it("search.events.cursor bound matches SEARCH_CURSOR", () => {
    const spec = MCP_TOOLS[TOOL_SEARCH_EVENTS]!;
    const cursor = spec.limits.find((l) => l.parameter.endsWith(".cursor"));
    expect(cursor!.bound).toBe(`${SEARCH_CURSOR.MIN}-${SEARCH_CURSOR.MAX}`);
  });

  it("search.events.previews bound matches CARD_PREVIEWS_CAP", () => {
    const spec = MCP_TOOLS[TOOL_SEARCH_EVENTS]!;
    const previews = spec.limits.find((l) => l.parameter.endsWith(".previews"));
    expect(previews).toBeDefined();
    expect(previews!.bound).toBe(`0-${CARD_PREVIEWS_CAP}`);
  });

  it("get_detail.media.previews bound matches MEDIA_PREVIEWS_CAP", () => {
    const spec = MCP_TOOLS[TOOL_EVENT_DETAIL]!;
    const previews = spec.limits.find((l) =>
      l.parameter.endsWith(".media.previews"),
    );
    expect(previews).toBeDefined();
    expect(previews!.bound).toBe(`0-${MEDIA_PREVIEWS_CAP}`);
  });

  it("every limit row uses the tool's dotted wire name as the parameter prefix", () => {
    for (const spec of MCP_TOOL_LIST) {
      for (const limit of spec.limits) {
        expect(limit.parameter.startsWith(`${spec.name}.`)).toBe(true);
      }
    }
  });
});

describe("MCP_TOOLS registry — descriptions + samples", () => {
  it("each tool has a non-empty description", () => {
    for (const spec of MCP_TOOL_LIST) {
      expect(spec.description.length).toBeGreaterThan(0);
    }
  });

  it("each tool has a parseable JSON sample response", () => {
    for (const spec of MCP_TOOL_LIST) {
      expect(() => JSON.parse(spec.sampleResponse)).not.toThrow();
    }
  });

  it("search.events sample response declares the new Card fields", () => {
    const sample = JSON.parse(
      MCP_TOOLS[TOOL_SEARCH_EVENTS]!.sampleResponse,
    ) as { results: Array<Record<string, unknown>> };
    const card = sample.results[0]!;
    expect(card).toHaveProperty("tags");
    expect(card).toHaveProperty("pricing");
    expect(card).toHaveProperty("ticketing_url");
    expect(card).toHaveProperty("previews");
    expect(card).toHaveProperty("has_more_previews");
    expect(card).not.toHaveProperty("location");
    expect(card).not.toHaveProperty("genres");
  });

  it("search.events sample passes the advertised outputSchema", () => {
    const sample = JSON.parse(MCP_TOOLS[TOOL_SEARCH_EVENTS]!.sampleResponse);
    expect(() => SearchEventsResultSchema.parse(sample)).not.toThrow();
  });

  it("get_detail sample passes the advertised outputSchema", () => {
    const sample = JSON.parse(MCP_TOOLS[TOOL_EVENT_DETAIL]!.sampleResponse);
    expect(() => EventDetailResultSchema.parse(sample)).not.toThrow();
  });
});
