import { afterEach, describe, expect, it, mock } from "bun:test";

import { checkVenueWithPlaces } from "./venue-check";

const ORIGINAL_FETCH = globalThis.fetch;

function mockSuggestions(suggestions: Array<{ name: string | null }>) {
  globalThis.fetch = mock(async () =>
    new Response(JSON.stringify({ suggestions }), { status: 200, headers: { "content-type": "application/json" } }),
  ) as unknown as typeof fetch;
}

function mockNetworkError() {
  globalThis.fetch = mock(async () => {
    throw new Error("network down");
  }) as unknown as typeof fetch;
}

function mockHttpError(status: number) {
  globalThis.fetch = mock(async () => new Response("{}", { status })) as unknown as typeof fetch;
}

afterEach(() => {
  globalThis.fetch = ORIGINAL_FETCH;
});

describe("checkVenueWithPlaces", () => {
  it("returns no findings when the top Places hit matches the venue_name", async () => {
    mockSuggestions([{ name: "TivoliVredenburg" }]);
    const findings = await checkVenueWithPlaces("TivoliVredenburg", "Utrecht", "http://localhost:8000", "t");
    expect(findings).toEqual([]);
  });

  it("returns no findings when venue_name is a whole-word of top hit", async () => {
    mockSuggestions([{ name: "The Paradiso Main Hall" }]);
    const findings = await checkVenueWithPlaces("Paradiso", "Amsterdam", "http://localhost:8000", "t");
    expect(findings).toEqual([]);
  });

  it("matches diacritics to their ASCII equivalents (Café ↔ Cafe)", async () => {
    // Regression: the normalizer used to strip every non-ASCII letter,
    // turning "Café" into "caf". That no longer matched Places' "Cafe"
    // and emitted a spurious mismatch. NFKD + combining-mark strip folds
    // diacritics into plain letters and keeps the match.
    mockSuggestions([{ name: "Cafe Central" }]);
    const findings = await checkVenueWithPlaces("Café Central", "Vienna", "http://localhost:8000", "t");
    expect(findings).toEqual([]);
  });

  it("flags mismatch when a short venue name is merely a letter substring of a Places word", async () => {
    // Regression: bugbot flagged that the old substring match would claim
    // "Bar" matches any venue with those letters inside a longer word
    // (e.g. "Barcelona Hotel"). Word-level match requires the tokens to
    // line up as standalone words.
    mockSuggestions([{ name: "Barcelona Hotel" }]);
    const findings = await checkVenueWithPlaces("Bar", "Utrecht", "http://localhost:8000", "t");
    expect(findings).toHaveLength(1);
    expect(findings[0]!.field).toBe("venue_name");
  });

  it("flags a mismatch when Places returns a different canonical name", async () => {
    mockSuggestions([{ name: "TivoliVredenburg" }]);
    const findings = await checkVenueWithPlaces("Club Nine", "Utrecht", "http://localhost:8000", "t");
    expect(findings).toHaveLength(1);
    expect(findings[0]!.field).toBe("venue_name");
    expect(findings[0]!.message).toContain("TivoliVredenburg");
    expect(findings[0]!.message).toContain("Club Nine");
    expect(findings[0]!.action).toContain("room inside");
    expect(findings[0]!.action).toContain("drafts guide --section venue");
  });

  it("flags absence when Places returns zero suggestions", async () => {
    mockSuggestions([]);
    const findings = await checkVenueWithPlaces("NonexistentVenue", "Utrecht", "http://localhost:8000", "t");
    expect(findings).toHaveLength(1);
    expect(findings[0]!.field).toBe("venue_name");
    expect(findings[0]!.message).toContain("no venue matching");
    expect(findings[0]!.action).toContain("drafts guide --section venue");
  });

  it("silently returns [] on network error", async () => {
    mockNetworkError();
    const findings = await checkVenueWithPlaces("Anywhere", "Somewhere", "http://localhost:8000", "t");
    expect(findings).toEqual([]);
  });

  it("silently returns [] on HTTP error", async () => {
    mockHttpError(500);
    const findings = await checkVenueWithPlaces("Anywhere", "Somewhere", "http://localhost:8000", "t");
    expect(findings).toEqual([]);
  });

  it("returns [] when venue_name is empty", async () => {
    mockSuggestions([{ name: "Something" }]);
    const findings = await checkVenueWithPlaces("   ", "Utrecht", "http://localhost:8000", "t");
    expect(findings).toEqual([]);
  });
});
