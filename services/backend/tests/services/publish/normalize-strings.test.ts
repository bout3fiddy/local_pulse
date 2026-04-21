import { describe, expect, it } from "bun:test";

import { decodeHtmlEntities, normalizeEventStrings, normalizeString } from "../../../src/services/publish/normalize-strings";
import type { EventDraftData } from "@localpulse/api-contracts";

describe("decodeHtmlEntities", () => {
  it("decodes named entities", () => {
    expect(decodeHtmlEntities("Drag &amp; Draw")).toBe("Drag & Draw");
    expect(decodeHtmlEntities("A &lt;b&gt; c")).toBe("A <b> c");
    expect(decodeHtmlEntities("say &quot;hi&quot;")).toBe('say "hi"');
    expect(decodeHtmlEntities("it&#39;s")).toBe("it's");
    expect(decodeHtmlEntities("it&#039;s")).toBe("it's");
    expect(decodeHtmlEntities("it&apos;s")).toBe("it's");
  });

  it("decodes numeric entities", () => {
    // &#8212; is em dash
    expect(decodeHtmlEntities("Cocobolo &#8212; release show")).toBe("Cocobolo — release show");
    expect(decodeHtmlEntities("&#8217;s")).toBe("’s");
  });

  it("decodes hex entities", () => {
    expect(decodeHtmlEntities("A&#x26;B")).toBe("A&B");
    expect(decodeHtmlEntities("em&#x2014;dash")).toBe("em—dash");
  });

  it("leaves non-entity text alone", () => {
    expect(decodeHtmlEntities("plain text")).toBe("plain text");
    expect(decodeHtmlEntities("")).toBe("");
  });

  it("leaves unknown entity references alone", () => {
    expect(decodeHtmlEntities("&unknown;")).toBe("&unknown;");
  });
});

describe("normalizeString", () => {
  it("trims and collapses whitespace", () => {
    expect(normalizeString("  foo   bar  ")).toBe("foo bar");
    expect(normalizeString("\t\nfoo\n\t")).toBe("foo");
  });

  it("decodes entities then normalizes", () => {
    expect(normalizeString("  Drag  &amp;  Draw  ")).toBe("Drag & Draw");
  });

  it("returns empty for null / undefined", () => {
    expect(normalizeString(null)).toBe("");
    expect(normalizeString(undefined)).toBe("");
  });
});

const sample = (overrides: Partial<EventDraftData> = {}): EventDraftData => {
  // Cast through `unknown` to sidestep the `optional vs null` mismatch on
  // fields that the schema declares optional-nullable — we want concrete
  // nulls here for deterministic test fixtures.
  const base = {
    title: "",
    event_datetime_ranges: [],
    venue_name: "",
    venue_city: null,
    event_type: null,
    tags: [],
    description: null,
    description_paragraphs: [],
    performers: [],
    lineup_text: null,
    pricing: null,
    embed_urls: [],
    ticketing_url: null,
    entities: [],
    is_cancelled: false,
    is_sold_out: false,
    is_postponed: false,
    is_music_event: true,
  } as unknown as EventDraftData;
  return { ...base, ...overrides };
};

describe("normalizeEventStrings", () => {
  it("decodes title and venue_name", () => {
    const out = normalizeEventStrings(
      sample({
        title: "Drag &amp; Draw",
        venue_name: "De Nijverheid&nbsp;",
      }),
    );
    expect(out.title).toBe("Drag & Draw");
    expect(out.venue_name).toBe("De Nijverheid");
  });

  it("decodes description paragraphs and drops empties", () => {
    const out = normalizeEventStrings(
      sample({
        description_paragraphs: ["first &#8212; para", "   ", "second"],
      }),
    );
    expect(out.description_paragraphs).toEqual(["first — para", "second"]);
  });

  it("null-coerces empty optional fields after decode", () => {
    const out = normalizeEventStrings(
      sample({
        venue_city: "  ",
        description: "&nbsp;",
        lineup_text: "",
      }),
    );
    expect(out.venue_city).toBeNull();
    expect(out.description).toBeNull();
    expect(out.lineup_text).toBeNull();
  });

  it("normalizes entity names and descriptions", () => {
    const out = normalizeEventStrings(
      sample({
        entities: [
          {
            name: "Siggy &amp; D1ns",
            entity_type: "performer",
            description: "Dutch duo &#8212; see live",
            event_role: null,
            links: null,
          },
        ],
      }),
    );
    expect(out.entities[0]?.name).toBe("Siggy & D1ns");
    expect(out.entities[0]?.description).toBe("Dutch duo — see live");
  });

  it("does not mutate the input", () => {
    const input = sample({ title: "Drag &amp; Draw" });
    const before = JSON.stringify(input);
    normalizeEventStrings(input);
    expect(JSON.stringify(input)).toBe(before);
  });
});

describe("normalizeEventStrings / regression — Cocobolo dedupe", () => {
  // The Cocobolo bug: two rows with the same underlying event but one
  // title was `Cocobolo` and the other `Cocobolo — Shooting From the Hip`.
  // After decode the em-dash is identical on both sides, enabling
  // normalized title comparison in dedupe.
  it("converges em-dash entity and literal forms", () => {
    const a = normalizeEventStrings(
      sample({ title: "Cocobolo &#8212; Shooting From the Hip" }),
    );
    const b = normalizeEventStrings(sample({ title: "Cocobolo — Shooting From the Hip" }));
    expect(a.title).toBe(b.title);
  });
});
