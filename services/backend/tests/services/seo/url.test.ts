/**
 * Canonical URL service tests.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { resetSettingsForTesting } from "../../../src/config/env";
import {
  buildEventPath,
  buildEventPathFromSearchBlob,
  buildEventSlug,
  normalizeCitySlugForLookup,
  resolveCitySlug,
  toAbsoluteUrl,
} from "../../../src/services/seo/url";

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
  });
});

afterEach(() => {
  setEnv({
    ENVIRONMENT: undefined,
    LOCAL_MODE: undefined,
    APP_NAME: undefined,
    OBSERVABILITY_PROVIDER: undefined,
    SITE_URL: undefined,
  });
});

describe("buildEventSlug", () => {
  test("empty title falls back to poster id", () => {
    expect(buildEventSlug(null, "abcd1234")).toBe("abcd1234");
    expect(buildEventSlug("", "abcd1234")).toBe("abcd1234");
  });

  test("joined with double-dash + poster id suffix", () => {
    expect(buildEventSlug("Summer Fest", "abcd1234")).toBe(
      "summer-fest--abcd1234",
    );
  });
});

describe("buildEventPath", () => {
  test("without city slug", () => {
    expect(buildEventPath({ citySlug: null, eventSlug: "foo--bar" })).toBe(
      "/events/e/foo--bar/",
    );
  });

  test("with city slug", () => {
    expect(
      buildEventPath({ citySlug: "amsterdam", eventSlug: "foo--bar" }),
    ).toBe("/events/amsterdam/e/foo--bar/");
  });
});

describe("resolveCitySlug", () => {
  test("explicit city wins over location", () => {
    expect(
      resolveCitySlug({ explicitCity: "Amsterdam", location: "Berlin" }),
    ).toBe("amsterdam");
  });

  test("falls back to location parts when no explicit", () => {
    // 3-part "Street, City, Country" → middle segment wins.
    expect(
      resolveCitySlug({
        location: "Some Street 1, Amsterdam, Netherlands",
      }),
    ).toBe("amsterdam");
  });

  test("strips leading postal code from location", () => {
    expect(
      resolveCitySlug({ location: "1012 AB Amsterdam" }),
    ).toBe("amsterdam");
  });

  test("skips venue-segment in 2-part location", () => {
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

describe("normalizeCitySlugForLookup", () => {
  test("trims and slugifies", () => {
    expect(normalizeCitySlugForLookup("  Amsterdam ")).toBe("amsterdam");
  });

  test("null stays null", () => {
    expect(normalizeCitySlugForLookup(null)).toBeNull();
  });

  test("empty string → null", () => {
    expect(normalizeCitySlugForLookup("")).toBeNull();
  });
});

describe("buildEventPathFromSearchBlob", () => {
  test("full blob produces city-scoped canonical path", () => {
    const path = buildEventPathFromSearchBlob({
      posterId: "abcd1234",
      searchBlob: {
        title: "Summer Fest",
        venue_name: "Paradiso",
        venue_city: "Amsterdam",
      },
    });
    expect(path).toBe("/events/amsterdam/e/summer-fest--abcd1234/");
  });

  test("missing title falls back to poster id slug", () => {
    const path = buildEventPathFromSearchBlob({
      posterId: "abcd1234",
      searchBlob: { venue_city: "Amsterdam" },
    });
    expect(path).toBe("/events/amsterdam/e/abcd1234/");
  });

  test("no search blob → id-only path", () => {
    const path = buildEventPathFromSearchBlob({
      posterId: "abcd1234",
      searchBlob: null,
    });
    expect(path).toBe("/events/e/abcd1234/");
  });

  test("HTML-escaped title is unescaped before slugging", () => {
    const path = buildEventPathFromSearchBlob({
      posterId: "abcd1234",
      searchBlob: { title: "Rock &amp; Roll" },
    });
    expect(path).toBe("/events/e/rock-roll--abcd1234/");
  });
});

describe("toAbsoluteUrl", () => {
  test("joins against site url", () => {
    expect(toAbsoluteUrl("/events/e/foo/", "https://localpulse.nl")).toBe(
      "https://localpulse.nl/events/e/foo/",
    );
  });

  test("strips trailing slash from base", () => {
    expect(toAbsoluteUrl("/sitemap.xml", "https://localpulse.nl/")).toBe(
      "https://localpulse.nl/sitemap.xml",
    );
  });

  test("drops leading slash from relative path", () => {
    // `new URL('/x', 'https://host/y/')` would lose the `/y/` base.
    // The builder preserves the site authority without chopping path.
    expect(toAbsoluteUrl("foo/bar", "https://localpulse.nl")).toBe(
      "https://localpulse.nl/foo/bar",
    );
  });
});
