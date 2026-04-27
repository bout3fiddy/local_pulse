import { describe, expect, it } from "bun:test";

import type { SearchEventCard } from "../wire";
import { formatSearchResults } from "./search";
import { makeStyles } from "./styles";

function card(overrides: Partial<SearchEventCard> = {}): SearchEventCard {
  return {
    poster_id: "p-1",
    title: "Test Event",
    event_datetime: "2026-04-27T18:00:00.000Z",
    venue_name: "De Helling",
    venue_city: "Utrecht",
    genres: null,
    frontend_url: "https://localpulse.nl/events/utrecht/e/test-event--abc12345/",
    ...overrides,
  };
}

const NOW = new Date("2026-04-27T12:00:00.000Z");
const STYLES_OFF = makeStyles(false);
const STYLES_ON = makeStyles(true);

describe("formatSearchResults", () => {
  it("renders the empty case", () => {
    expect(
      formatSearchResults(
        { results: [], next_cursor: null },
        { query: "x", city: undefined, time_intent: undefined },
        STYLES_OFF,
        NOW,
      ),
    ).toBe("No events found.\n");
  });

  it("groups by date bucket with monochrome styles (snapshot)", () => {
    const results = [
      card({ title: "Today Show", event_datetime: "2026-04-27T18:00:00.000Z", poster_id: "p-1", frontend_url: "https://localpulse.nl/u/today" }),
      card({ title: "Tomorrow Show", event_datetime: "2026-04-28T19:00:00.000Z", poster_id: "p-2", frontend_url: "https://localpulse.nl/u/tomorrow" }),
      card({ title: "Next Week", event_datetime: "2026-05-08T18:00:00.000Z", poster_id: "p-3", venue_name: "dB's", venue_city: "Utrecht", frontend_url: "https://localpulse.nl/u/next-week" }),
      card({ title: "August Festival", event_datetime: "2026-08-01T11:30:00.000Z", poster_id: "p-4", venue_name: "De Nijverheid", venue_city: "Utrecht", frontend_url: "https://localpulse.nl/u/aug-fest" }),
    ];
    const out = formatSearchResults(
      { results, next_cursor: 10 },
      { query: "utrecht", city: "utrecht", time_intent: "upcoming" },
      STYLES_OFF,
      NOW,
    );
    expect(out).toMatchSnapshot();
  });

  it("falls back gracefully when title is null and venue_city is missing", () => {
    const results = [
      card({ title: null, venue_city: null, event_datetime: null, frontend_url: "https://localpulse.nl/u/x" }),
    ];
    const out = formatSearchResults(
      { results, next_cursor: null },
      { query: "x", city: undefined, time_intent: undefined },
      STYLES_OFF,
      NOW,
    );
    expect(out).toContain("Untitled");
    expect(out).toContain("(undated)");
    expect(out).toContain("De Helling");
  });

  it("emits ANSI when styles enabled (tripwire)", () => {
    const out = formatSearchResults(
      { results: [card()], next_cursor: null },
      { query: "x", city: undefined, time_intent: "upcoming" },
      STYLES_ON,
      NOW,
    );
    expect(out).toContain("\x1b[");
  });

  // CWE-150 regression: a malicious event title / venue / URL must not
  // emit raw ESC / OSC / CSI bytes that the operator's terminal would
  // interpret. Surrounding ANSI from styles.title() / styles.url()
  // remains; only the untrusted-input bytes are stripped.
  it("strips terminal control sequences from server-sourced fields", () => {
    const malicious = card({
      title: "Cool Show\x1b]52;c;Zm9vYmFy\x07",
      venue_name: "Sneaky Venue\x1b[31m",
      venue_city: "Utrecht\x07",
      frontend_url: "https://localpulse.nl/x\x1b]8;;mailto:evil@x\x07",
    });
    const out = formatSearchResults(
      { results: [malicious], next_cursor: null },
      { query: "x", city: undefined, time_intent: "upcoming" },
      STYLES_OFF,
      NOW,
    );
    // No ESC / OSC / CSI start bytes should remain in the rendered output.
    expect(out.includes("\x1b")).toBe(false);
    expect(out.includes("\x07")).toBe(false);
    // Visible text survives sans control chars.
    expect(out).toContain("Cool Show]52;c;Zm9vYmFy");
    expect(out).toContain("Sneaky Venue[31m");
    expect(out).toContain("Utrecht");
  });
});
