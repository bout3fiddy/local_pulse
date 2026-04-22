/**
 * Slug + URL grammar contract tests.
 *
 * These tests pin the grammar every downstream module depends on. If
 * these change, publish/SEO/sitemap/frontend URLs all move in lockstep.
 *
 * The location-fallback tests are the regression guard for WP-08's
 * split-brain bug: publish and SEO must produce byte-equal paths for
 * the same input, including when `venue_city` is absent and only
 * `venue_address` is parseable.
 */

import { describe, expect, test } from "bun:test";

import {
  buildEventPath,
  buildEventSlug,
  createCitySlug,
  createSlug,
  EVENT_PATH_NO_CITY_REGEX,
  EVENT_PATH_WITH_CITY_REGEX,
  getPosterIdFromSlug,
  isSlugMatch,
  joinEventPath,
  normalizeCitySlugForLookup,
  normalizeLocationCityCandidate,
  normalizeSlugCandidate,
  parseEventSlug,
  resolveCitySlug,
  SLUG_POSTER_SEPARATOR,
} from "./grammar";

// ---------------------------------------------------------------------------
// createSlug
// ---------------------------------------------------------------------------

describe("createSlug", () => {
  test("empty input returns empty", () => {
    expect(createSlug("")).toBe("");
  });

  test("simple text", () => {
    expect(createSlug("Hello World")).toBe("hello-world");
  });

  test("strips special characters", () => {
    expect(createSlug("Event @ The Club!")).toBe("event-the-club");
    expect(createSlug("DJ's Night Out")).toBe("djs-night-out");
  });

  test("normalizes unicode diacritics to ASCII", () => {
    expect(createSlug("Café München")).toBe("cafe-munchen");
    expect(createSlug("Björk Concert")).toBe("bjork-concert");
    expect(createSlug("Niño Español")).toBe("nino-espanol");
  });

  test("collapses whitespace/underscores/dashes", () => {
    expect(createSlug("Hello    World")).toBe("hello-world");
    expect(createSlug("hello_world_event")).toBe("hello-world-event");
    expect(createSlug("Hello---World")).toBe("hello-world");
  });

  test("strips leading/trailing hyphens", () => {
    expect(createSlug("---Hello---")).toBe("hello");
  });

  test("respects maxLength without leaving trailing dash", () => {
    const r = createSlug("Hello World Test", 11);
    expect(r.length).toBeLessThanOrEqual(11);
    expect(r.endsWith("-")).toBe(false);
  });

  test("preserves numbers", () => {
    expect(createSlug("Event 2024")).toBe("event-2024");
    expect(createSlug("80s Night")).toBe("80s-night");
  });
});

describe("normalizeSlugCandidate / isSlugMatch", () => {
  test("trims + slugifies", () => {
    expect(normalizeSlugCandidate("  Cool Show  ")).toBe("cool-show");
    expect(normalizeSlugCandidate(null)).toBe("");
  });

  test("match is case/diacritic-insensitive", () => {
    expect(isSlugMatch("Cool Show", "cool-show")).toBe(true);
    expect(isSlugMatch("Cool Show", "other-show")).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// City slug helpers
// ---------------------------------------------------------------------------

describe("normalizeLocationCityCandidate", () => {
  test("strips leading postal digits", () => {
    expect(normalizeLocationCityCandidate("1012 AB Amsterdam")).toBe("Amsterdam");
  });

  test("keeps the full string when stripping would empty it", () => {
    expect(normalizeLocationCityCandidate("123")).toBe("123");
  });

  test("keeps mixed-case tokens intact", () => {
    expect(normalizeLocationCityCandidate("New York")).toBe("New York");
  });
});

describe("createCitySlug", () => {
  test("returns null for empty/nullish input", () => {
    expect(createCitySlug(null)).toBeNull();
    expect(createCitySlug("")).toBeNull();
    expect(createCitySlug(undefined)).toBeNull();
  });

  test("normalizes postal-prefixed cities", () => {
    expect(createCitySlug("3511 BD Utrecht")).toBe("utrecht");
  });

  test("slugifies display names", () => {
    expect(createCitySlug("New York")).toBe("new-york");
  });
});

describe("normalizeCitySlugForLookup", () => {
  test("slugifies existing slug-ish input", () => {
    expect(normalizeCitySlugForLookup("  Amsterdam ")).toBe("amsterdam");
  });

  test("empty string returns null", () => {
    expect(normalizeCitySlugForLookup("")).toBeNull();
  });

  test("null stays null", () => {
    expect(normalizeCitySlugForLookup(null)).toBeNull();
  });
});

describe("resolveCitySlug", () => {
  test("explicit city wins over location", () => {
    expect(
      resolveCitySlug({ explicitCity: "Amsterdam", location: "Berlin" }),
    ).toBe("amsterdam");
  });

  test("falls back to 3-part location middle segment", () => {
    expect(
      resolveCitySlug({
        location: "Some Street 1, Amsterdam, Netherlands",
      }),
    ).toBe("amsterdam");
  });

  test("strips postal prefix from single-part location", () => {
    expect(resolveCitySlug({ location: "1012 AB Amsterdam" })).toBe(
      "amsterdam",
    );
  });

  test("2-part location + matching venue name picks the second segment", () => {
    expect(
      resolveCitySlug({
        location: "Paradiso, Amsterdam",
        venueName: "Paradiso",
      }),
    ).toBe("amsterdam");
  });

  test("returns null when nothing resolvable", () => {
    expect(resolveCitySlug({})).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Event slug + path
// ---------------------------------------------------------------------------

describe("buildEventSlug", () => {
  test("joined with -- + poster id", () => {
    expect(buildEventSlug("Summer Fest", "abcd1234")).toBe(
      "summer-fest--abcd1234",
    );
  });

  test("empty title falls back to poster id", () => {
    expect(buildEventSlug(null, "abcd1234")).toBe("abcd1234");
    expect(buildEventSlug("", "abcd1234")).toBe("abcd1234");
    expect(buildEventSlug("   ", "abcd1234")).toBe("abcd1234");
  });
});

describe("joinEventPath", () => {
  test("emits city-scoped path when city slug present", () => {
    expect(joinEventPath({ citySlug: "amsterdam", eventSlug: "x--y" })).toBe(
      "/events/amsterdam/e/x--y/",
    );
  });

  test("emits city-less path when city slug absent", () => {
    expect(joinEventPath({ citySlug: null, eventSlug: "x--y" })).toBe(
      "/events/e/x--y/",
    );
  });
});

describe("buildEventPath", () => {
  test("renders canonical path with explicit city", () => {
    expect(
      buildEventPath({
        posterId: "abc-123",
        title: "My Cool Event",
        venueCity: "Amsterdam",
      }),
    ).toBe("/events/amsterdam/e/my-cool-event--abc-123/");
  });

  test("no city + unparseable address falls back to city-less path", () => {
    expect(
      buildEventPath({ posterId: "abc-123", title: "Test", venueCity: null }),
    ).toBe("/events/e/test--abc-123/");
  });

  test("unicode city is slug-normalized", () => {
    expect(
      buildEventPath({
        posterId: "def",
        title: "Show",
        venueCity: "Köln",
      }),
    ).toBe("/events/koln/e/show--def/");
  });

  test("whitespace on title + city is stripped", () => {
    expect(
      buildEventPath({
        posterId: "xyz",
        title: "  Spaced Title  ",
        venueCity: "  Utrecht  ",
      }),
    ).toBe("/events/utrecht/e/spaced-title--xyz/");
  });

  // --- Regression guards for WP-08 ------------------------------------------

  test("falls back to venue_address when venue_city is null (3-part address)", () => {
    // Before WP-08 the publish-side builder emitted `/events/e/...` here
    // while SEO emitted `/events/amsterdam/e/...` - split-brain canonical.
    expect(
      buildEventPath({
        posterId: "abc-123",
        title: "Show",
        venueCity: null,
        venueAddress: "Weteringschans 6-8, Amsterdam, Netherlands",
        venueName: "Paradiso",
      }),
    ).toBe("/events/amsterdam/e/show--abc-123/");
  });

  test("falls back to venue_address with 2-part + matching venue name", () => {
    expect(
      buildEventPath({
        posterId: "abc-123",
        title: "Show",
        venueCity: null,
        venueAddress: "Paradiso, Amsterdam",
        venueName: "Paradiso",
      }),
    ).toBe("/events/amsterdam/e/show--abc-123/");
  });

  test("strips postal prefix from single-segment address", () => {
    expect(
      buildEventPath({
        posterId: "abc-123",
        title: "Show",
        venueCity: null,
        venueAddress: "1012 AB Amsterdam",
      }),
    ).toBe("/events/amsterdam/e/show--abc-123/");
  });

  test("explicit city wins even when venue_address is present", () => {
    expect(
      buildEventPath({
        posterId: "abc-123",
        title: "Show",
        venueCity: "Rotterdam",
        venueAddress: "Street, Amsterdam, Netherlands",
      }),
    ).toBe("/events/rotterdam/e/show--abc-123/");
  });
});

// ---------------------------------------------------------------------------
// parseEventSlug (legacy-suffix regression guard)
// ---------------------------------------------------------------------------

describe("parseEventSlug", () => {
  test("current format: `--<uuid>` parsed", () => {
    const { base_slug, poster_suffix } = parseEventSlug(
      "summer-fest--00000000-0000-0000-0000-000000000001",
    );
    expect(base_slug).toBe("summer-fest");
    expect(poster_suffix).toBe("00000000-0000-0000-0000-000000000001");
  });

  test("legacy hex8 suffix parsed", () => {
    const { base_slug, poster_suffix } = parseEventSlug("summer-fest-deadbeef");
    expect(base_slug).toBe("summer-fest");
    expect(poster_suffix).toBe("deadbeef");
  });

  test("legacy hex8-counter suffix parsed", () => {
    const { base_slug, poster_suffix } = parseEventSlug(
      "summer-fest-deadbeef-2",
    );
    expect(base_slug).toBe("summer-fest");
    expect(poster_suffix).toBe("deadbeef");
  });

  test("non-hex tail is treated as title", () => {
    const { base_slug, poster_suffix } = parseEventSlug("summer-fest-zzzzzzzz");
    expect(base_slug).toBe("summer-fest-zzzzzzzz");
    expect(poster_suffix).toBeNull();
  });

  test("short tail is treated as title", () => {
    const { base_slug, poster_suffix } = parseEventSlug("summer-fest-deadbee");
    expect(base_slug).toBe("summer-fest-deadbee");
    expect(poster_suffix).toBeNull();
  });

  test("bare title returns null suffix", () => {
    const { base_slug, poster_suffix } = parseEventSlug("summer-fest");
    expect(base_slug).toBe("summer-fest");
    expect(poster_suffix).toBeNull();
  });

  test("parser round-trips backend-produced slugs", () => {
    // Regression guard: frontend parser MUST consume backend-produced
    // slugs. If `buildEventSlug` ever changes, this catches the drift.
    const built = buildEventSlug(
      "Summer Fest",
      "abcd1234-5678-90ab-cdef-1234567890ab",
    );
    const { base_slug, poster_suffix } = parseEventSlug(built);
    expect(base_slug).toBe("summer-fest");
    expect(poster_suffix).toBe("abcd1234-5678-90ab-cdef-1234567890ab");
  });
});

describe("getPosterIdFromSlug", () => {
  test("extracts poster id tail after `--`", () => {
    expect(
      getPosterIdFromSlug("summer-fest--abcd1234-5678-90ab-cdef-1234567890ab"),
    ).toBe("abcd1234-5678-90ab-cdef-1234567890ab");
  });

  test("returns the whole string when no separator", () => {
    expect(getPosterIdFromSlug("just-a-slug")).toBe("just-a-slug");
  });

  test("empty string returns null", () => {
    expect(getPosterIdFromSlug("")).toBeNull();
  });
});

describe("path regexes + separator constant", () => {
  test("with-city regex matches canonical paths", () => {
    expect(EVENT_PATH_WITH_CITY_REGEX.test("/events/amsterdam/e/show--abc/")).toBe(
      true,
    );
    expect(EVENT_PATH_NO_CITY_REGEX.test("/events/e/show--abc/")).toBe(true);
  });

  test("separator constant matches spec", () => {
    expect(SLUG_POSTER_SEPARATOR).toBe("--");
  });
});
