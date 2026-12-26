/**
 * Event-page JSON + Markdown builders — shape parity with
 * `EventPageDocumentSchema`, presence of load-bearing fields in markdown.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import type { EventDetail } from "@localpulse/api-contracts";
import { EventPageDocumentSchema } from "@localpulse/api-contracts";

import { resetSettingsForTesting } from "../../../src/config/env";
import {
  buildEventJsonBody,
  buildEventMarkdownBody,
  buildEventPageDocument,
} from "../../../src/services/seo/event-representations";
import { buildEventPageMetadata } from "../../../src/services/seo/metadata";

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
      event_datetime_ranges: [{ start: "2026-05-01T20:00:00+02:00" }],
      performers: ["Band A", "Band B"],
      pricing: null,
      event_page_url: null,
      is_recurring: false,
      recurrence_pattern: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      start_time_unknown: false,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
      tags: ["jazz", "live"],
      moods: ["energetic"],
      embed_urls: [
        { url: "https://instagram.com/p/abc", platform: "instagram" },
      ],
    },
    poster_url: "/api/posters/abcd1234.jpg",
    poster_media: [
      {
        id: "m-1",
        poster_id: "abcd1234",
        media_type: "image",
        sort_order: 0,
        is_primary: true,
        width: 1200,
        height: 800,
        media_url: "/api/posters/abcd1234.jpg",
        preview_url: null,
      },
    ],
    entities: [],
    venue_name: "Paradiso",
    venue_city: "Amsterdam",
    venue_maps_url: null,
    ...overrides,
  } as EventDetail;
}

describe("buildEventPageDocument", () => {
  test("produces a document that parses against EventPageDocumentSchema", () => {
    const detail = fixture();
    const metadata = buildEventPageMetadata(detail);
    const doc = buildEventPageDocument(detail, metadata);
    const parsed = EventPageDocumentSchema.safeParse(doc);
    expect(parsed.success).toBe(true);
  });

  test("canonical_url is absolute", () => {
    const detail = fixture();
    const metadata = buildEventPageMetadata(detail);
    const doc = buildEventPageDocument(detail, metadata);
    expect(doc.canonical_url.startsWith("https://localpulse.nl/")).toBe(true);
    expect(doc.canonical_path.startsWith("/events/")).toBe(true);
  });

  test("performers come from metadata (already-normalized)", () => {
    const detail = fixture({
      event: {
        ...fixture().event,
        performers: ["  Band A  ", "", "Band B"],
      } as EventDetail["event"],
    });
    const metadata = buildEventPageMetadata(detail);
    const doc = buildEventPageDocument(detail, metadata);
    expect(doc.performers).toEqual(["Band A", "Band B"]);
  });
});

describe("buildEventJsonBody", () => {
  test("emits valid JSON", () => {
    const detail = fixture();
    const metadata = buildEventPageMetadata(detail);
    const doc = buildEventPageDocument(detail, metadata);
    const body = buildEventJsonBody(doc);
    const parsed = JSON.parse(body);
    expect(parsed.title).toBe("Summer Fest");
    expect(parsed.canonical_url).toBe(doc.canonical_url);
  });
});

describe("buildEventMarkdownBody", () => {
  test("contains title as H1, venue, performers, canonical URL", () => {
    const detail = fixture();
    const metadata = buildEventPageMetadata(detail);
    const doc = buildEventPageDocument(detail, metadata);
    const body = buildEventMarkdownBody(doc);
    expect(body.startsWith("# Summer Fest\n")).toBe(true);
    expect(body).toContain("Paradiso");
    expect(body).toContain("Amsterdam");
    expect(body).toContain("Band A, Band B");
    expect(body).toContain("Canonical URL: https://localpulse.nl/events/amsterdam/e/summer-fest--abcd1234/");
  });

  test("renders event_datetime_display when available", () => {
    const detail = fixture();
    const metadata = buildEventPageMetadata(detail);
    const doc = buildEventPageDocument(detail, metadata);
    const body = buildEventMarkdownBody(doc);
    expect(body).toMatch(/\*\*When:\*\*/);
  });

  test("renders status flags when cancelled / sold out", () => {
    const detail = fixture({
      event: {
        ...fixture().event,
        is_cancelled: true,
      } as EventDetail["event"],
    });
    const metadata = buildEventPageMetadata(detail);
    const doc = buildEventPageDocument(detail, metadata);
    const body = buildEventMarkdownBody(doc);
    expect(body).toContain("**Cancelled**");
  });

  test("renders embed URLs under ## Links", () => {
    const detail = fixture();
    const metadata = buildEventPageMetadata(detail);
    const doc = buildEventPageDocument(detail, metadata);
    const body = buildEventMarkdownBody(doc);
    expect(body).toContain("## Links");
    expect(body).toContain("instagram: https://instagram.com/p/abc");
  });

  test("range-only events (no datetime, no display) still render When from first range", () => {
    // Regression: if an event carries only event_datetime_ranges (no
    // event_datetime and no event_datetime_display), the markdown
    // representation used to drop timing info entirely. Fall back to
    // the first range's start/stop so the .md variant stays
    // self-contained for agents.
    const detail = fixture({
      event: {
        ...fixture().event,
        event_datetime: null,
        event_datetime_ranges: [
          { start: "2026-06-01T20:00:00+02:00", stop: "2026-06-01T23:00:00+02:00" },
        ],
      } as unknown as EventDetail["event"],
    });
    const doc = {
      ...buildEventPageDocument(detail, buildEventPageMetadata(detail)),
      event_datetime: null,
      event_datetime_display: null,
    };
    const body = buildEventMarkdownBody(doc);
    expect(body).toMatch(/\*\*When:\*\* 2026-06-01T20:00:00\+02:00 → 2026-06-01T23:00:00\+02:00/);
  });

  test("metadata fields are separated by blank lines (GFM paragraphs)", () => {
    // Regression: consecutive `**Field:** value` lines without a blank
    // line between them form a single soft-break paragraph in strict
    // GFM/CommonMark renderers, merging the fields visually. Each field
    // must end with a blank line so it renders as its own paragraph.
    const detail = fixture();
    const metadata = buildEventPageMetadata(detail);
    const doc = buildEventPageDocument(detail, metadata);
    const body = buildEventMarkdownBody(doc);

    for (const pair of [
      ["When", "Where"],
      ["Where", "Performers"],
      ["Performers", "Tags"],
      ["Tags", "Tickets"],
    ] as const) {
      const [a, b] = pair;
      const re = new RegExp(`\\*\\*${a}:\\*\\*[^\\n]*\\n\\n\\*\\*${b}:\\*\\*`);
      expect(body).toMatch(re);
    }
  });
});
