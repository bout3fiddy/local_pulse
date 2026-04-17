/**
 * Snapshot test for event-detail HTML rendering.
 *
 * Invokes the pure `renderEventPageHtml` helper against a canned fixture
 * dist directory (`tests/snapshots/seo/`) so the test never needs a DB
 * or a real Vite build. Any drift in meta / OG / JSON-LD structure flips
 * the assertion — keep this golden aligned with Python output.
 */

import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { resetSettingsForTesting } from "../../../src/config/env";
import { renderEventPageHtml } from "../../../src/routes/seo/events";
import { resetHtmlShellCacheForTesting } from "../../../src/services/seo/html-shell";
import { buildEventPageMetadata } from "../../../src/services/seo/metadata";
import type { EventDetail } from "@localpulse/api-contracts";

const SNAPSHOTS_DIR = resolve(
  dirname(fileURLToPath(import.meta.url)),
  "../../snapshots/seo",
);

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
  resetHtmlShellCacheForTesting();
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

function fixture(overrides: Partial<EventDetail> = {}): EventDetail {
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
      description: "A night of music at Paradiso.",
      schedule: null,
      event_datetime: "2026-05-01T20:00:00+02:00",
      event_datetimes: null,
      performers: ["Band A"],
      pricing: null,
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
    venue_maps_url: null,
    ...overrides,
  } as EventDetail;
}

describe("renderEventPageHtml", () => {
  test("injects canonical <title> + description + OG/Twitter tags", () => {
    const metadata = buildEventPageMetadata(fixture());
    const html = renderEventPageHtml(metadata, {
      distDir: SNAPSHOTS_DIR,
      noindex: false,
    });

    expect(html).toContain("<title>Summer Fest | Local Pulse</title>");
    expect(html).toContain(
      '<meta name="description" content="A night of music at Paradiso." />',
    );
    expect(html).toContain(
      '<link rel="canonical" href="https://localpulse.nl/events/amsterdam/e/summer-fest--abcd1234/" />',
    );
    expect(html).toContain('<meta property="og:type" content="event" />');
    expect(html).toContain(
      '<meta property="og:title" content="Summer Fest" />',
    );
    expect(html).toContain(
      '<meta name="twitter:card" content="summary_large_image" />',
    );
    expect(html).toContain('<meta property="og:image:width" content="1200" />');
    expect(html).toContain(
      '<meta property="og:image:height" content="800" />',
    );
  });

  test("baseline OG/Twitter/canonical/JSON-LD tags are stripped", () => {
    const metadata = buildEventPageMetadata(fixture());
    const html = renderEventPageHtml(metadata, {
      distDir: SNAPSHOTS_DIR,
      noindex: false,
    });
    expect(html).not.toContain('content="Baseline"');
    expect(html).not.toContain('"@type":"WebSite"');
  });

  test("noindex=true injects robots meta", () => {
    const metadata = buildEventPageMetadata(fixture());
    const html = renderEventPageHtml(metadata, {
      distDir: SNAPSHOTS_DIR,
      noindex: true,
    });
    expect(html).toContain(
      '<meta name="robots" content="noindex, nofollow" />',
    );
  });

  test("missing image uses twitter:card summary (no summary_large_image)", () => {
    const metadata = buildEventPageMetadata(
      fixture({ poster_url: "", poster_media: [] }),
    );
    const html = renderEventPageHtml(metadata, {
      distDir: SNAPSHOTS_DIR,
      noindex: false,
    });
    expect(html).toContain('<meta name="twitter:card" content="summary" />');
    expect(html).not.toContain("twitter:card\" content=\"summary_large_image");
  });

  test("JSON-LD script tag is HTML-escaped", () => {
    const metadata = buildEventPageMetadata(fixture());
    const html = renderEventPageHtml(metadata, {
      distDir: SNAPSHOTS_DIR,
      noindex: false,
    });
    // `<` inside the JSON-LD body must be escaped.
    const jsonLdMatch = html.match(
      /<script type="application\/ld\+json">([^<]*)<\/script>/,
    );
    expect(jsonLdMatch).not.toBeNull();
    const body = jsonLdMatch?.[1] ?? "";
    expect(body).not.toContain("<");
  });
});
