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
  it("returns no findings or warnings when the top Places hit matches the venue_name", async () => {
    mockSuggestions([{ name: "TivoliVredenburg" }]);
    const result = await checkVenueWithPlaces("TivoliVredenburg", "Utrecht", "http://localhost:8000", "t");
    expect(result).toEqual({ findings: [], warnings: [] });
  });

  it("returns no findings or warnings when venue_name is a whole-word of top hit", async () => {
    mockSuggestions([{ name: "The Paradiso Main Hall" }]);
    const result = await checkVenueWithPlaces("Paradiso", "Amsterdam", "http://localhost:8000", "t");
    expect(result).toEqual({ findings: [], warnings: [] });
  });

  it("matches diacritics to their ASCII equivalents (Café ↔ Cafe)", async () => {
    // Regression: the normalizer used to strip every non-ASCII letter,
    // turning "Café" into "caf". That no longer matched Places' "Cafe"
    // and emitted a spurious mismatch. NFKD + combining-mark strip folds
    // diacritics into plain letters and keeps the match.
    mockSuggestions([{ name: "Cafe Central" }]);
    const result = await checkVenueWithPlaces("Café Central", "Vienna", "http://localhost:8000", "t");
    expect(result).toEqual({ findings: [], warnings: [] });
  });

  it("flags mismatch when a short venue name is merely a letter substring of a Places word", async () => {
    // Regression: bugbot flagged that the old substring match would claim
    // "Bar" matches any venue with those letters inside a longer word
    // (e.g. "Barcelona Hotel"). Word-level match requires the tokens to
    // line up as standalone words.
    mockSuggestions([{ name: "Barcelona Hotel" }]);
    const result = await checkVenueWithPlaces("Bar", "Utrecht", "http://localhost:8000", "t");
    expect(result.findings).toHaveLength(1);
    expect(result.findings[0]!.field).toBe("venue_name");
    expect(result.warnings).toEqual([]);
  });

  it("flags a mismatch when Places returns a different canonical name", async () => {
    mockSuggestions([{ name: "TivoliVredenburg" }]);
    const result = await checkVenueWithPlaces("Club Nine", "Utrecht", "http://localhost:8000", "t");
    expect(result.findings).toHaveLength(1);
    expect(result.findings[0]!.field).toBe("venue_name");
    expect(result.findings[0]!.message).toContain("TivoliVredenburg");
    expect(result.findings[0]!.message).toContain("Club Nine");
    expect(result.findings[0]!.action).toContain("room inside");
    expect(result.findings[0]!.rule_id).toBe("venue.places_different_match");
    expect(result.findings[0]!.charter_anchor).toBe("venue");
    expect(result.warnings).toEqual([]);
  });

  it("flags absence when Places returns zero suggestions", async () => {
    mockSuggestions([]);
    const result = await checkVenueWithPlaces("NonexistentVenue", "Utrecht", "http://localhost:8000", "t");
    expect(result.findings).toHaveLength(1);
    expect(result.findings[0]!.field).toBe("venue_name");
    expect(result.findings[0]!.message).toContain("no venue matching");
    expect(result.findings[0]!.rule_id).toBe("venue.places_no_match");
    expect(result.findings[0]!.charter_anchor).toBe("venue");
    expect(result.warnings).toEqual([]);
  });

  it("surfaces a warning (not a finding) on network error", async () => {
    mockNetworkError();
    const result = await checkVenueWithPlaces("Anywhere", "Somewhere", "http://localhost:8000", "t");
    expect(result.findings).toEqual([]);
    expect(result.warnings).toHaveLength(1);
    expect(result.warnings[0]!.field).toBe("venue_name");
    expect(result.warnings[0]!.message).toContain("couldn't reach");
    expect(result.warnings[0]!.action).toContain("network down");
  });

  it("surfaces a warning (not a finding) on HTTP error", async () => {
    mockHttpError(500);
    const result = await checkVenueWithPlaces("Anywhere", "Somewhere", "http://localhost:8000", "t");
    expect(result.findings).toEqual([]);
    expect(result.warnings).toHaveLength(1);
    expect(result.warnings[0]!.action).toContain("HTTP 500");
  });

  it("returns no findings or warnings when venue_name is empty", async () => {
    mockSuggestions([{ name: "Something" }]);
    const result = await checkVenueWithPlaces("   ", "Utrecht", "http://localhost:8000", "t");
    expect(result).toEqual({ findings: [], warnings: [] });
  });
});
