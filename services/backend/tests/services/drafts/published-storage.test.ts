/**
 * Regression tests for `services/drafts/published-storage`.
 *
 * The CDN-preference ordering is load-bearing: `buildPublishedUrl()`
 * always returns `bases[0]`, so `allowedPublicBaseUrls()` MUST list the
 * poster CDN before the raw R2 origin whenever both are configured.
 * Previously the ordering was reversed, which silently routed every
 * generated poster link through R2 and defeated the CDN override.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { resetSettingsForTesting } from "../../../src/config/env";
import {
  allowedPublicBaseUrls,
  buildPublishedUrl,
} from "../../../src/services/drafts/published-storage";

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
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "https://localpulse.nl",
  });
});

afterEach(() => {
  setEnv({
    R2_PUBLIC_URL: undefined,
    POSTER_CDN_PUBLIC_URL: undefined,
  });
});

describe("allowedPublicBaseUrls", () => {
  test("returns the poster CDN BEFORE the raw R2 URL when both are set", () => {
    setEnv({
      R2_PUBLIC_URL: "https://pub-12345.r2.dev",
      POSTER_CDN_PUBLIC_URL: "https://cdn.localpulse.nl",
    });
    const bases = allowedPublicBaseUrls();
    expect(bases).toEqual([
      "https://cdn.localpulse.nl",
      "https://pub-12345.r2.dev",
    ]);
  });

  test("tolerates a single URL in either slot", () => {
    setEnv({
      R2_PUBLIC_URL: "https://pub-12345.r2.dev",
      POSTER_CDN_PUBLIC_URL: undefined,
    });
    expect(allowedPublicBaseUrls()).toEqual(["https://pub-12345.r2.dev"]);

    setEnv({
      R2_PUBLIC_URL: undefined,
      POSTER_CDN_PUBLIC_URL: "https://cdn.localpulse.nl",
    });
    expect(allowedPublicBaseUrls()).toEqual(["https://cdn.localpulse.nl"]);
  });

  test("dedupes identical URLs without collapsing order", () => {
    setEnv({
      R2_PUBLIC_URL: "https://cdn.localpulse.nl/",
      POSTER_CDN_PUBLIC_URL: "https://cdn.localpulse.nl",
    });
    expect(allowedPublicBaseUrls()).toEqual(["https://cdn.localpulse.nl"]);
  });
});

describe("buildPublishedUrl", () => {
  test("mints URLs against the poster CDN, not the raw R2 origin", () => {
    setEnv({
      R2_PUBLIC_URL: "https://pub-12345.r2.dev",
      POSTER_CDN_PUBLIC_URL: "https://cdn.localpulse.nl",
    });
    expect(buildPublishedUrl("posters/abc/hero.jpg")).toBe(
      "https://cdn.localpulse.nl/posters/abc/hero.jpg",
    );
  });

  test("falls back to /api/posters when no public base is configured", () => {
    setEnv({
      R2_PUBLIC_URL: undefined,
      POSTER_CDN_PUBLIC_URL: undefined,
    });
    expect(buildPublishedUrl("posters/abc/hero.jpg")).toBe(
      "/api/posters/posters/abc/hero.jpg",
    );
  });
});
