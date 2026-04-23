/**
 * SEO metadata service tests.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import type { EventDetail } from "@localpulse/api-contracts";

import { resetSettingsForTesting } from "../../../src/config/env";
import {
  buildEventPageMetadata,
  escapeJsonLdForScriptTag,
} from "../../../src/services/seo/metadata";

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    APP_NAME: "Local Pulse",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "https://localpulse.nl",
    DEFAULT_TIMEZONE: "Europe/Amsterdam",
  });
});

afterEach(() => {
  setEnv({
    ENVIRONMENT: undefined,
    LOCAL_MODE: undefined,
    APP_NAME: undefined,
    OBSERVABILITY_PROVIDER: undefined,
    SITE_URL: undefined,
    DEFAULT_TIMEZONE: undefined,
  });
});

function buildFixture(overrides: Partial<EventDetail> = {}): EventDetail {
  return {
    poster: {
      poster_id: "abcd1234",
      file_path: null,
      status: "compiled",
      ticketing_url: "https://example.com/tickets",
    },
    event: {
      event_id: "evt-1",
      title: "Summer Fest",
      description: "A night of music and dance at Paradiso.",
      schedule: null,
      event_datetime: "2026-05-01T20:00:00+02:00",
      event_datetimes: null,
      performers: ["Band A", "Band B"],
      pricing: { amount: 25, currency: "eur" },
      event_page_url: null,
      is_recurring: false,
      recurrence_pattern: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
    },
    poster_url: "/api/posters/abcd1234.jpg",
    poster_media: [
      {
        media_id: "m-1",
        media_type: "image/jpeg",
        media_url: "/api/posters/abcd1234.jpg",
        thumbnail_url: null,
        width: 1200,
        height: 800,
        display_order: 0,
        is_primary: true,
        caption: null,
      },
    ],
    entities: [],
    venue_name: "Paradiso",
    venue_city: "Amsterdam",
    venue_maps_url: "https://maps.google.com/?q=Paradiso",
    ...overrides,
  } as EventDetail;
}

describe("buildEventPageMetadata", () => {
  test("canonical URL is absolute + city-scoped", () => {
    const md = buildEventPageMetadata(buildFixture());
    expect(md.canonical_path).toBe(
      "/events/amsterdam/e/summer-fest--abcd1234/",
    );
    expect(md.canonical_url).toBe(
      "https://localpulse.nl/events/amsterdam/e/summer-fest--abcd1234/",
    );
  });

  test("title, description, og image, image dimensions all present", () => {
    const md = buildEventPageMetadata(buildFixture());
    expect(md.title).toBe("Summer Fest");
    expect(md.description).toBe("A night of music and dance at Paradiso.");
    expect(md.image_url).toBe("https://localpulse.nl/api/posters/abcd1234.jpg");
    expect(md.image_width).toBe(1200);
    expect(md.image_height).toBe(800);
    expect(md.image_alt).toBe("Event poster");
  });

  test("JSON-LD includes Event schema with Place + Offer + performers", () => {
    const md = buildEventPageMetadata(buildFixture());
    expect(md.json_ld).not.toBeNull();
    const parsed = JSON.parse(md.json_ld as string) as Record<string, unknown>;
    expect(parsed["@context"]).toBe("https://schema.org");
    expect(parsed["@type"]).toBe("Event");
    expect(parsed.name).toBe("Summer Fest");
    expect(parsed.eventStatus).toBe("https://schema.org/EventScheduled");
    expect(parsed.eventAttendanceMode).toBe(
      "https://schema.org/OfflineEventAttendanceMode",
    );
    const location = parsed.location as Record<string, unknown>;
    expect(location.name).toBe("Paradiso");
    expect(location.url).toBe("https://maps.google.com/?q=Paradiso");
    const offers = parsed.offers as Array<Record<string, unknown>>;
    expect(offers[0]?.url).toBe("https://example.com/tickets");
    expect(offers[0]?.priceCurrency).toBe("EUR");
    expect(offers[0]?.price).toBe("25");
    const performers = parsed.performer as Array<Record<string, unknown>>;
    expect(performers).toHaveLength(2);
    expect(performers[0]?.name).toBe("Band A");
  });

  test("sold-out changes offer availability", () => {
    const md = buildEventPageMetadata(
      buildFixture({
        event: {
          ...buildFixture().event,
          is_sold_out: true,
        },
      }),
    );
    const parsed = JSON.parse(md.json_ld as string) as Record<string, unknown>;
    const offers = parsed.offers as Array<Record<string, unknown>>;
    expect(offers[0]?.availability).toBe("https://schema.org/SoldOut");
  });

  test("cancelled status propagates", () => {
    const md = buildEventPageMetadata(
      buildFixture({
        event: { ...buildFixture().event, is_cancelled: true },
      }),
    );
    const parsed = JSON.parse(md.json_ld as string) as Record<string, unknown>;
    expect(parsed.eventStatus).toBe("https://schema.org/EventCancelled");
  });

  test("description truncates to 179 chars + ellipsis", () => {
    const longDesc = "a".repeat(300);
    const md = buildEventPageMetadata(
      buildFixture({
        event: { ...buildFixture().event, description: longDesc },
      }),
    );
    expect(md.description.length).toBeLessThanOrEqual(180);
    expect(md.description.endsWith("…")).toBe(true);
  });

  test("no venue name → no JSON-LD", () => {
    const md = buildEventPageMetadata(
      buildFixture({
        venue_name: null,
      }),
    );
    expect(md.json_ld).toBeNull();
  });

  test("no event_datetime → no JSON-LD", () => {
    const md = buildEventPageMetadata(
      buildFixture({
        event: { ...buildFixture().event, event_datetime: null },
      }),
    );
    expect(md.json_ld).toBeNull();
  });

  test("image URL already absolute is preserved", () => {
    const md = buildEventPageMetadata(
      buildFixture({
        poster_url: "https://cdn.example.com/img.jpg",
      }),
    );
    expect(md.image_url).toBe("https://cdn.example.com/img.jpg");
  });

  test("entities[] emit Person performer nodes regardless of free-form entity_type", () => {
    // Regression: AGENTS.md forbids pattern-matching on `entity_type`
    // values. Every performer node must emit `@type: Person` — even
    // when the free-form value (e.g. "band") would match legacy
    // group-keyword heuristics.
    const md = buildEventPageMetadata(
      buildFixture({
        entities: [
          {
            entity_id: 1,
            name: "DJ Nobu",
            entity_type: "dj",
            description: null,
            event_role: null,
            links: [{ type: "spotify", url: "https://open.spotify.com/artist/nobu" }],
          },
          {
            entity_id: 2,
            name: "Iguana Death Cult",
            entity_type: "band",
            description: null,
            event_role: null,
            links: null,
          },
        ],
      }),
    );
    const parsed = JSON.parse(md.json_ld as string) as Record<string, unknown>;
    const performers = parsed.performer as Array<Record<string, unknown>>;
    expect(performers).toHaveLength(2);
    expect(performers[0]).toEqual({
      "@type": "Person",
      name: "DJ Nobu",
      sameAs: ["https://open.spotify.com/artist/nobu"],
    });
    expect(performers[1]).toEqual({
      "@type": "Person",
      name: "Iguana Death Cult",
    });
  });

  test("entities[] takes precedence over flat performers[]", () => {
    const md = buildEventPageMetadata(
      buildFixture({
        event: { ...buildFixture().event, performers: ["Should Be Ignored"] },
        entities: [
          {
            entity_id: 1,
            name: "Real Performer",
            entity_type: "musician",
            description: null,
            event_role: null,
            links: null,
          },
        ],
      }),
    );
    const parsed = JSON.parse(md.json_ld as string) as Record<string, unknown>;
    const performers = parsed.performer as Array<Record<string, unknown>>;
    expect(performers).toHaveLength(1);
    expect(performers[0]?.name).toBe("Real Performer");
  });

  test("empty entities + flat performers[] → Person fallback (no PerformingGroup)", () => {
    const md = buildEventPageMetadata(buildFixture());
    const parsed = JSON.parse(md.json_ld as string) as Record<string, unknown>;
    const performers = parsed.performer as Array<Record<string, unknown>>;
    for (const node of performers) {
      expect(node["@type"]).toBe("Person");
    }
  });
});

describe("escapeJsonLdForScriptTag", () => {
  test("escapes angle brackets + ampersand", () => {
    const escaped = escapeJsonLdForScriptTag('{"x":"<script>&</script>"}');
    expect(escaped).toBe('{"x":"\\u003cscript\\u003e\\u0026\\u003c/script\\u003e"}');
  });

  test("escapes U+2028 and U+2029", () => {
    const escaped = escapeJsonLdForScriptTag("a\u2028b\u2029c");
    expect(escaped).toBe("a\\u2028b\\u2029c");
  });
});
