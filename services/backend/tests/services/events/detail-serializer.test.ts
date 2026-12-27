/**
 * Detail-serializer tests — pins the fallback rules ported from
 * `event_detail.py:build_event_detail_from_search_blob`.
 *
 * Coverage:
 *   - bad/missing search_blob returns an empty-blob shape (no crash).
 *   - HTML entities in title / description / performers are unescaped.
 *   - Pricing: structured `events.pricing` wins over search_blob; blob
 *     `price` is aliased to `pricing` when `pricing` is absent.
 *   - `event_datetime_ranges` from the events row surfaces verbatim.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";

import { resetSettingsForTesting } from "../../../src/config/env";
import {
  buildEventDetail,
  type EventDetailRow,
} from "../../../src/services/events/detail";
import { buildEventPageMetadata } from "../../../src/services/seo/metadata";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.DEFAULT_CURRENCY = "EUR";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

function baseRow(overrides: Partial<EventDetailRow> = {}): EventDetailRow {
  return {
    poster_id: "poster-1",
    file_path: "posters/poster-1.jpg",
    status: "compiled",
    user_provided_urls: null,
    ticketing_url: null,
    enriched_at: new Date("2026-04-17T10:00:00Z"),
    uploaded_by: null,
    search_blob: null,
    event_description: null,
    description_paragraphs: null,
    tags: null,
    lineup_text: null,
    event_embed_urls: null,
    event_pricing: null,
    event_datetime_ranges: null,
    ...overrides,
  };
}

describe("buildEventDetail", () => {
  test("bad search_blob → empty blob (no crash, default title)", () => {
    const row = baseRow({ search_blob: "not-json" });
    const detail = buildEventDetail({
      row,
      posterUrl: "/api/posters/poster-1.jpg",
      posterMedia: [],
      entityRows: [],
    });
    expect(detail).not.toBeNull();
    expect(detail!.event.title).toBe("Event");
    expect(detail!.event.description).toBeNull();
    expect(detail!.venue_name).toBeNull();
  });

  test("HTML entities unescaped on title, description, performers", () => {
    const row = baseRow({
      search_blob: {
        title: "Jazz &amp; Co",
        description: "Sax &amp; Drums",
        artists: ["Me &amp; You", "Soul &rsquo;n Funk"],
      },
      event_description: "Sax &amp; Drums",
    });
    const detail = buildEventDetail({
      row,
      posterUrl: "/api/posters/poster-1.jpg",
      posterMedia: [],
      entityRows: [],
    });
    expect(detail!.event.title).toBe("Jazz & Co");
    expect(detail!.event.description).toBe("Sax & Drums");
    expect(detail!.event.performers).toEqual([
      "Me & You",
      "Soul \u2019n Funk",
    ]);
  });

  test("pricing fallback: blob `price` aliased to `pricing`", () => {
    const row = baseRow({
      search_blob: { title: "X", price: "€10" },
    });
    const detail = buildEventDetail({
      row,
      posterUrl: "/api/posters/poster-1.jpg",
      posterMedia: [],
      entityRows: [],
    });
    expect(detail!.event.pricing).toEqual({
      amount: 10,
      currency: "EUR",
      details: "€10",
    });
  });

  test("structured event_pricing wins over search_blob", () => {
    const row = baseRow({
      search_blob: { title: "X", pricing: "€5" },
      event_pricing: { free: true },
    });
    const detail = buildEventDetail({
      row,
      posterUrl: "/api/posters/poster-1.jpg",
      posterMedia: [],
      entityRows: [],
    });
    expect(detail!.event.pricing).toEqual({ free: true });
  });

  test("event_datetime_ranges pass through verbatim", () => {
    const ranges = [{ start: "2026-04-17T20:00:00Z", stop: "2026-04-18T02:00:00Z" }];
    const row = baseRow({
      search_blob: { title: "X" },
      event_datetime_ranges: ranges,
    });
    const detail = buildEventDetail({
      row,
      posterUrl: "/api/posters/poster-1.jpg",
      posterMedia: [],
      entityRows: [],
    });
    expect(detail!.event.event_datetime_ranges).toEqual(ranges);
  });

  test("owner-scoped response includes uploaded_by", () => {
    const row = baseRow({
      search_blob: { title: "X" },
      uploaded_by: "owner@example.com",
    });
    const detail = buildEventDetail({
      row,
      posterUrl: "/api/posters/poster-1.jpg",
      posterMedia: [],
      entityRows: [],
      includePrivate: true,
    });
    expect(
      (detail!.poster as Record<string, unknown>).uploaded_by,
    ).toBe("owner@example.com");
  });

  test("unknown start time → every date is a bare local day", () => {
    const detail = buildEventDetail({
      row: baseRow({
        search_blob: {
          title: "Puppet show",
          start_time_unknown: true,
          event_datetime: "2027-07-03T12:00:00+02:00",
          event_datetimes: ["2027-07-03T12:00:00+02:00", "2027-07-04T12:00:00+02:00"],
        },
        event_datetime_ranges: [
          { start: "2027-07-03T12:00:00+02:00", stop: null },
          { start: "2027-07-04T12:00:00+02:00", stop: "2027-07-06T12:00:00+02:00" },
        ],
      }),
      posterUrl: "/p.jpg",
      posterMedia: [],
      entityRows: [],
    })!;
    expect(detail.event.start_time_unknown).toBe(true);
    expect(detail.event.event_datetime).toBe("2027-07-03");
    expect(detail.event.event_datetimes).toEqual(["2027-07-03", "2027-07-04"]);
    expect(detail.event.event_datetime_ranges).toEqual([
      { start: "2027-07-03", stop: null },
      { start: "2027-07-04", stop: "2027-07-06" },
    ]);

    const metadata = buildEventPageMetadata(detail);
    expect(metadata.event_datetime_display).toBe("Saturday, 03 July 2027");
    expect(metadata.event_datetime_iso).toBe("2027-07-03");
  });
});
