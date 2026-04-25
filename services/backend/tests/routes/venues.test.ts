/**
 * Venue autocomplete route + client tests.
 *
 * We stub `safeFetch` with `mock.module` so the tests do not depend on
 * undici's MockAgent (which is a shim under Bun's runtime). The stub
 * captures the outgoing URL + headers + body so we can prove the client
 * sends the field mask + API key described in `autocomplete.py:24`.
 *
 * - `buildVenueSuggestions` — pure normalization.
 * - `fetchGooglePlacesAutocomplete` — asserts request URL + headers +
 *   error handling.
 * - Route handler — short-circuit, validation, happy path, 500 envelope.
 */

import {
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  mock,
  test,
} from "bun:test";
import { Hono } from "hono";

import { resetSettingsForTesting } from "../../src/config/env";
import { resetBypassWarningForTesting } from "../../src/auth/bypass";

interface FetchCall {
  url: string;
  init: Record<string, unknown>;
}
interface FetchStub {
  readonly calls: FetchCall[];
  response: () => { status: number; body: unknown };
}

const fetchStub: FetchStub = {
  calls: [],
  response: () => ({ status: 200, body: { suggestions: [] } }),
};

beforeAll(() => {
  // Stub the SSRF-safe fetch wrapper for every test in this module.
  mock.module("../../src/shared/fetch", () => ({
    DEFAULT_TIMEOUT_MS: 10_000,
    DEFAULT_MAX_REDIRECTS: 3,
    DEFAULT_USER_AGENT: "test",
    safeFetch: async (url: string, init: Record<string, unknown>) => {
      fetchStub.calls.push({ url, init });
      const { status, body } = fetchStub.response();
      return new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      });
    },
  }));
});

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
  resetBypassWarningForTesting();
}

beforeEach(() => {
  fetchStub.calls.length = 0;
  fetchStub.response = () => ({ status: 200, body: { suggestions: [] } });
  setEnv({
    ENVIRONMENT: "test",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "http://localhost:8000",
    LOCAL_MODE: "true",
    AUTH_BYPASS: "true",
    AUTH_BYPASS_IN_TESTS: "true",
    AUTH_BYPASS_USER_EMAIL: "dev@example.com",
    AUTH_BYPASS_USER_ID: "00000000-0000-0000-0000-000000000111",
    AUTH_BYPASS_TOKEN: "dev-token",
    GOOGLE_PLACES_API_KEY: "test-key",
    GOOGLE_PLACES_AUTOCOMPLETE_API_URL:
      "https://places.googleapis.test/v1/places:autocomplete",
  });
});

afterEach(() => {
  setEnv({
    LOCAL_MODE: undefined,
    AUTH_BYPASS: undefined,
    AUTH_BYPASS_IN_TESTS: undefined,
    GOOGLE_PLACES_API_KEY: undefined,
    GOOGLE_PLACES_AUTOCOMPLETE_API_URL: undefined,
  });
});

// Dynamic imports AFTER the `mock.module` install (see beforeAll).
const [
  { buildVenueSuggestions },
  {
    DEFAULT_FIELD_MASK,
    fetchGooglePlacesAutocomplete,
    GooglePlacesAPIError,
  },
  { registerVenueRoutes },
] = await Promise.all([
  import("../../src/services/venues"),
  import("../../src/clients/google-places"),
  import("../../src/routes/venues"),
]);

import type { AppEnv } from "../../src/app/createApp";

describe("buildVenueSuggestions", () => {
  test("normalizes structured_format mainText/secondaryText into label", () => {
    const suggestions = buildVenueSuggestions([
      {
        placeId: "ChIJ-abc",
        structuredFormat: {
          mainText: { text: "Paradiso" },
          secondaryText: { text: "Weteringschans 6, Amsterdam" },
        },
      },
    ]);
    expect(suggestions).toHaveLength(1);
    const first = suggestions[0];
    if (!first) throw new Error("expected suggestion");
    expect(first.name).toBe("Paradiso");
    expect(first.address).toBe("Weteringschans 6, Amsterdam");
    expect(first.label).toBe("Paradiso - Weteringschans 6, Amsterdam");
    expect(first.place_id).toBe("ChIJ-abc");
    expect(first.provider).toBe("google_places");
    expect(first.google_maps_uri).toContain("maps/search");
  });

  test("falls back to text when structured_format is absent", () => {
    const suggestions = buildVenueSuggestions([
      { placeId: "p1", text: { text: "Somewhere in Berlin" } },
    ]);
    expect(suggestions).toHaveLength(1);
    const first = suggestions[0];
    if (!first) throw new Error("expected suggestion");
    expect(first.name).toBe("Somewhere in Berlin");
    expect(first.address).toBe("");
    expect(first.label).toBe("Somewhere in Berlin");
  });

  test("deduplicates by lowercase label", () => {
    expect(
      buildVenueSuggestions([
        { placeId: "a", structuredFormat: { mainText: { text: "Paradiso" } } },
        { placeId: "b", structuredFormat: { mainText: { text: "paradiso" } } },
      ]),
    ).toHaveLength(1);
  });

  test("drops predictions with no usable label", () => {
    expect(
      buildVenueSuggestions([
        { placeId: "x", structuredFormat: { mainText: { text: "" } } },
      ]),
    ).toHaveLength(0);
  });
});

describe("fetchGooglePlacesAutocomplete", () => {
  const API_URL = "https://places.googleapis.test/v1/places:autocomplete";

  test("sends API key + field mask headers to the autocomplete URL", async () => {
    fetchStub.response = () => ({
      status: 200,
      body: {
        suggestions: [
          {
            placePrediction: {
              placeId: "ChIJxyz",
              structuredFormat: {
                mainText: { text: "Paradiso" },
                secondaryText: { text: "Amsterdam" },
              },
            },
          },
        ],
      },
    });

    const payload = await fetchGooglePlacesAutocomplete(
      { apiKey: "secret", apiUrl: API_URL },
      { query: "paradiso" },
    );
    expect(payload.suggestions.length).toBe(1);
    expect(fetchStub.calls).toHaveLength(1);
    const call = fetchStub.calls[0];
    if (!call) throw new Error("expected call");
    expect(call.url).toBe(API_URL);
    const headers = (call.init.headers ?? {}) as Record<string, string>;
    expect(headers["X-Goog-Api-Key"]).toBe("secret");
    expect(headers["X-Goog-FieldMask"]).toBe(DEFAULT_FIELD_MASK);
    expect(call.init.method).toBe("POST");
  });

  test("throws GooglePlacesAPIError on HTTP 500", async () => {
    fetchStub.response = () => ({ status: 500, body: { error: "boom" } });
    await expect(
      fetchGooglePlacesAutocomplete(
        { apiKey: "secret", apiUrl: API_URL },
        { query: "paradiso" },
      ),
    ).rejects.toBeInstanceOf(GooglePlacesAPIError);
  });

  test("throws GooglePlacesAPIError when the payload fails schema validation", async () => {
    fetchStub.response = () => ({
      status: 200,
      body: { suggestions: "not-an-array" },
    });
    await expect(
      fetchGooglePlacesAutocomplete(
        { apiKey: "secret", apiUrl: API_URL },
        { query: "x" },
      ),
    ).rejects.toBeInstanceOf(GooglePlacesAPIError);
  });
});

describe("GET /api/venues/autocomplete", () => {
  test("short queries short-circuit with an empty list, no network call", async () => {
    const app = new Hono<AppEnv>();
    registerVenueRoutes(app);
    const res = await app.request("/api/venues/autocomplete?query=ab");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ suggestions: [] });
    expect(fetchStub.calls).toHaveLength(0);
  });

  test("returns 422 when query exceeds length limit", async () => {
    const app = new Hono<AppEnv>();
    registerVenueRoutes(app);
    const longQuery = "a".repeat(300);
    const res = await app.request(
      `/api/venues/autocomplete?query=${longQuery}`,
    );
    expect(res.status).toBe(422);
    expect(fetchStub.calls).toHaveLength(0);
  });

  test("proxies Google response and returns normalized suggestions", async () => {
    fetchStub.response = () => ({
      status: 200,
      body: {
        suggestions: [
          {
            placePrediction: {
              placeId: "ChIJ-abc",
              structuredFormat: {
                mainText: { text: "Paradiso" },
                secondaryText: { text: "Weteringschans 6" },
              },
            },
          },
        ],
      },
    });
    const app = new Hono<AppEnv>();
    registerVenueRoutes(app);
    const res = await app.request("/api/venues/autocomplete?query=paradiso");
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      suggestions: ReadonlyArray<{ label: string }>;
    };
    expect(body.suggestions).toHaveLength(1);
    const first = body.suggestions[0];
    if (!first) throw new Error("expected suggestion");
    expect(first.label).toBe("Paradiso - Weteringschans 6");
  });

  test("surfaces Google 5xx as HTTP 500 with Python envelope", async () => {
    fetchStub.response = () => ({ status: 500, body: { error: "boom" } });
    const app = new Hono<AppEnv>();
    registerVenueRoutes(app);
    const res = await app.request("/api/venues/autocomplete?query=paradiso");
    expect(res.status).toBe(500);
    const body = (await res.json()) as { detail: string };
    expect(body.detail).toContain("Could not fetch venue suggestions");
  });
});
