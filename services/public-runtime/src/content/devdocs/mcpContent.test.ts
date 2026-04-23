/**
 * Devdocs ↔ MCP registry drift regression.
 *
 * Asserts that `TOOL_DOCS` and `LIMIT_ROWS` (the data the `/dev` MCP tab
 * renders) match `MCP_TOOLS` on every field the audit caught drifting:
 * section enum (no `performers|venue|pulse_script`), `time_intent` enum
 * (no `upcoming`), and limit bounds (no "1-6" on sections).
 *
 * If someone edits the docs without touching the registry — or edits the
 * registry without re-running the renderer — this test fails.
 */
import { describe, expect, it } from "vitest";

import {
  EVENT_DETAIL_SECTIONS,
  MCP_TOOL_LIST,
  SEARCH_CURSOR,
  SEARCH_LIMIT,
  SEARCH_TIME_INTENT_VALUES,
  TOOL_EVENT_DETAIL,
  TOOL_SEARCH_EVENTS,
} from "@localpulse/api-contracts";

import { LIMIT_ROWS, TOOL_DOCS } from "./mcpContent";

describe("TOOL_DOCS ↔ MCP_TOOLS drift", () => {
  it("renders one ToolDoc per registry entry in the same order", () => {
    expect(TOOL_DOCS.map((d) => d.name)).toEqual(
      MCP_TOOL_LIST.map((s) => s.name),
    );
  });

  it("names are the two dotted wire names", () => {
    expect(TOOL_DOCS.map((d) => d.name)).toEqual([
      TOOL_SEARCH_EVENTS,
      TOOL_EVENT_DETAIL,
    ]);
  });

  it("get_summary is absent from the rendered docs", () => {
    expect(TOOL_DOCS.map((d) => d.name)).not.toContain(
      "localpulse.events.get_summary",
    );
  });

  it("purpose text comes from the registry description", () => {
    for (const doc of TOOL_DOCS) {
      const spec = MCP_TOOL_LIST.find((s) => s.name === doc.name);
      expect(doc.purpose).toBe(spec!.description);
    }
  });

  it("arguments text comes from the registry argsDoc", () => {
    for (const doc of TOOL_DOCS) {
      const spec = MCP_TOOL_LIST.find((s) => s.name === doc.name);
      expect([...doc.arguments]).toEqual([...spec!.argsDoc]);
    }
  });

  it("sampleResponse is the registry sampleResponse", () => {
    for (const doc of TOOL_DOCS) {
      const spec = MCP_TOOL_LIST.find((s) => s.name === doc.name);
      expect(doc.sampleResponse).toBe(spec!.sampleResponse);
    }
  });

  it("search.events arguments advertise time_intent values from the schema only", () => {
    const doc = TOOL_DOCS.find((d) => d.name === TOOL_SEARCH_EVENTS)!;
    const timeIntentLine = doc.arguments.find((a) =>
      a.startsWith("time_intent"),
    );
    expect(timeIntentLine).toBeDefined();
    for (const intent of SEARCH_TIME_INTENT_VALUES) {
      expect(timeIntentLine).toContain(intent);
    }
    // Never re-advertise the rejected `upcoming` value.
    expect(timeIntentLine).not.toContain("upcoming");
  });

  it("get_detail arguments enumerate exactly EVENT_DETAIL_SECTIONS", () => {
    const doc = TOOL_DOCS.find((d) => d.name === TOOL_EVENT_DETAIL)!;
    const sectionsLine = doc.arguments.find((a) => a.startsWith("sections:"));
    expect(sectionsLine).toBeDefined();
    for (const section of EVENT_DETAIL_SECTIONS) {
      expect(sectionsLine).toContain(section);
    }
    // Dropped sections that used to drift in devdocs (poster + legacy names).
    for (const dropped of ["poster", "performers", "pulse_script"]) {
      expect(sectionsLine).not.toContain(dropped);
    }
  });
});

describe("LIMIT_ROWS ↔ MCP_TOOLS drift", () => {
  it("is the concatenation of every tool's limits in registry order", () => {
    const expected = MCP_TOOL_LIST.flatMap((s) => s.limits);
    expect([...LIMIT_ROWS]).toEqual([...expected]);
  });

  it("sections bound renders 1-<enumSize> (not the legacy 1-6)", () => {
    const row = LIMIT_ROWS.find((r) => r.parameter.endsWith(".sections"));
    expect(row).toBeDefined();
    expect(row!.bound).toBe(`1-${EVENT_DETAIL_SECTIONS.length}`);
    expect(row!.bound).not.toBe("1-6");
  });

  it("search.events.limit bound follows SEARCH_LIMIT", () => {
    const row = LIMIT_ROWS.find(
      (r) => r.parameter === `${TOOL_SEARCH_EVENTS}.limit`,
    );
    expect(row!.bound).toBe(`${SEARCH_LIMIT.MIN}-${SEARCH_LIMIT.MAX}`);
  });

  it("search.events.cursor bound follows SEARCH_CURSOR", () => {
    const row = LIMIT_ROWS.find(
      (r) => r.parameter === `${TOOL_SEARCH_EVENTS}.cursor`,
    );
    expect(row!.bound).toBe(`${SEARCH_CURSOR.MIN}-${SEARCH_CURSOR.MAX}`);
  });
});

describe("TOOL_DOCS — no rendered drift artefacts in any field", () => {
  // Aggregated smoke test for the audit regressions. The property under
  // test is "you can render every ToolDoc into prose and never emit a
  // schema-rejected literal."
  it("rendered prose never advertises rejected time_intent or section values", () => {
    const rendered = TOOL_DOCS.map((d) =>
      [d.name, d.purpose, ...d.arguments, ...d.notes, d.sampleResponse].join("\n"),
    ).join("\n\n");

    // `upcoming` has never been an MCP time_intent — see DECISIONS.md.
    expect(rendered).not.toMatch(/time_intent[^\n]*upcoming/);

    // Dropped sections must not appear as section-enum values. We look for
    // the `|` pattern specifically so prose like "from a venue" in a
    // different context stays allowed.
    expect(rendered).not.toMatch(/\bperformers\|/);
    expect(rendered).not.toMatch(/\|poster\b/);
    expect(rendered).not.toMatch(/pulse_script/);
  });
});
