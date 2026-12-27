import { afterAll, beforeAll, describe, expect, test } from "bun:test";

import {
  GooglePlacesAPIError,
  type AutocompleteResponsePayload,
  type PlaceDetailsResponse,
} from "../../../src/clients/google-places";
import { resolveVenueCity } from "../../../src/services/publish/venue-resolver";
import { resetSettingsForTesting } from "../../../src/config/env";

beforeAll(() => {
  process.env.GOOGLE_PLACES_API_KEY = "test-key";
  resetSettingsForTesting();
});

afterAll(() => {
  delete process.env.GOOGLE_PLACES_API_KEY;
  resetSettingsForTesting();
});

describe("resolveVenueCity", () => {
  test("returns the locality from Google address components", async () => {
    const autocomplete: AutocompleteResponsePayload = {
      suggestions: [
        {
          placePrediction: {
            placeId: "abc-ekko",
            text: { text: "EKKO, Utrecht" },
          },
        },
      ],
    };
    const details: PlaceDetailsResponse = {
      id: "abc-ekko",
      displayName: { text: "EKKO" },
      addressComponents: [
        { types: ["locality", "political"], longText: "Utrecht" },
        { types: ["country", "political"], longText: "Netherlands" },
      ],
      formattedAddress: "Bemuurde Weerd, Utrecht, Netherlands",
    };
    const result = await resolveVenueCity(
      { venueName: "EKKO", cityHint: "Amsterdam" },
      {
        fetchAutocomplete: async () => autocomplete,
        fetchDetails: async () => details,
      },
    );
    expect(result).toEqual({
      resolvedCity: "Utrecht",
      resolvedCountry: "NL",
      placeId: "abc-ekko",
      confidence: "high",
    });
  });

  test("falls back to postal_town when locality is missing", async () => {
    const result = await resolveVenueCity(
      { venueName: "Some UK Venue" },
      {
        fetchAutocomplete: async () => ({
          suggestions: [{ placePrediction: { placeId: "p-uk" } }],
        }),
        fetchDetails: async () => ({
          id: "p-uk",
          addressComponents: [
            { types: ["postal_town"], longText: "London" },
            { types: ["country"], longText: "United Kingdom" },
          ],
        }),
      },
    );
    expect(result.resolvedCity).toBe("London");
    expect(result.confidence).toBe("high");
  });

  const madridVenue = {
    fetchDetails: async () => ({
      id: "p-madrid",
      addressComponents: [
        { types: ["locality"], longText: "Madrid" },
        { types: ["country"], longText: "Spain", shortText: "ES" },
      ],
    }),
  };

  test("looks the country up and never assumes one in the query", async () => {
    let asked = "";
    const result = await resolveVenueCity(
      { venueName: "Teatro Victoria", cityHint: "Madrid" },
      {
        ...madridVenue,
        fetchAutocomplete: async (_settings, { query }) => {
          asked = query;
          return { suggestions: [{ placePrediction: { placeId: "p-madrid" } }] };
        },
      },
    );
    expect(asked).toBe("Teatro Victoria Madrid");
    expect(result).toMatchObject({ resolvedCity: "Madrid", resolvedCountry: "ES" });
  });

  test("ignores a match in another country than the draft gives", async () => {
    const result = await resolveVenueCity(
      { venueName: "Teatro Victoria", countryCode: "NL" },
      {
        ...madridVenue,
        fetchAutocomplete: async () => ({
          suggestions: [{ placePrediction: { placeId: "p-madrid" } }],
        }),
      },
    );
    expect(result.confidence).toBe("none");
  });

  test("returns `none` when autocomplete has no suggestions", async () => {
    const result = await resolveVenueCity(
      { venueName: "Nonexistent Venue" },
      {
        fetchAutocomplete: async () => ({ suggestions: [] }),
        fetchDetails: async () => {
          throw new Error("details should not be called");
        },
      },
    );
    expect(result).toEqual({ resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" });
  });

  test("swallows GooglePlacesAPIError and returns `none`", async () => {
    const result = await resolveVenueCity(
      { venueName: "EKKO" },
      {
        fetchAutocomplete: async () => {
          throw new GooglePlacesAPIError("HTTP 500");
        },
      },
    );
    expect(result.confidence).toBe("none");
  });

  test("returns `low` confidence when placeId resolves but locality missing", async () => {
    const result = await resolveVenueCity(
      { venueName: "Obscure Venue" },
      {
        fetchAutocomplete: async () => ({
          suggestions: [{ placePrediction: { placeId: "p-no-locality" } }],
        }),
        fetchDetails: async () => ({
          id: "p-no-locality",
          addressComponents: [{ types: ["country"], longText: "Netherlands" }],
        }),
      },
    );
    expect(result.resolvedCity).toBeNull();
    expect(result.placeId).toBe("p-no-locality");
    expect(result.confidence).toBe("low");
  });

  test("returns `none` for empty venue name without calling Google", async () => {
    let called = false;
    const result = await resolveVenueCity(
      { venueName: "" },
      {
        fetchAutocomplete: async () => {
          called = true;
          return { suggestions: [] };
        },
      },
    );
    expect(result).toEqual({ resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" });
    expect(called).toBe(false);
  });
});

describe("resolveVenueCity / no API key", () => {
  test("returns `none` when GOOGLE_PLACES_API_KEY is not configured", async () => {
    delete process.env.GOOGLE_PLACES_API_KEY;
    resetSettingsForTesting();
    let called = false;
    const result = await resolveVenueCity(
      { venueName: "EKKO" },
      {
        fetchAutocomplete: async () => {
          called = true;
          return { suggestions: [] };
        },
      },
    );
    expect(result).toEqual({ resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" });
    expect(called).toBe(false);
    process.env.GOOGLE_PLACES_API_KEY = "test-key";
    resetSettingsForTesting();
  });
});

describe("resolveVenueCity / transient fetch failures", () => {
  test("swallows AbortError timeouts from safeFetch", async () => {
    const abortErr = new Error("The operation was aborted");
    abortErr.name = "AbortError";
    const result = await resolveVenueCity(
      { venueName: "EKKO" },
      {
        fetchAutocomplete: async () => {
          throw abortErr;
        },
      },
    );
    expect(result).toEqual({ resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" });
  });

  test("swallows ECONNREFUSED / fetch-failed style errors", async () => {
    const result = await resolveVenueCity(
      { venueName: "EKKO" },
      {
        fetchAutocomplete: async () => {
          throw new Error("fetch failed: connect ECONNREFUSED 127.0.0.1:443");
        },
      },
    );
    expect(result).toEqual({ resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" });
  });

  test("rethrows programmer errors (non-transport)", async () => {
    await expect(
      resolveVenueCity(
        { venueName: "EKKO" },
        {
          fetchAutocomplete: async () => {
            throw new TypeError("cannot read property 'id' of undefined");
          },
        },
      ),
    ).rejects.toBeInstanceOf(TypeError);
  });
});
