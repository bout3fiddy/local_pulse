/**
 * Happy-path + negative round-trip parsing for every major schema.
 */
import { describe, expect, it } from "bun:test";

import {
  ApiErrorEnvelopeSchema,
  BatchEventDetailRequestSchema,
  CatalogResponseSchema,
  CitiesListArgsSchema,
  CityCatalogFeedSchema,
  DraftMediaSchema,
  DraftSchema,
  EntityCreateSchema,
  EntityPatchSchema,
  EventDetailArgsSchema,
  EventDetailSchema,
  EventDraftDataSchema,
  EventPatchSchema,
  EventSummarySchema,
  EventsListArgsSchema,
  EventsQuerySchema,
  JsonRpcRequestSchema,
  PosterMediaSchema,
  PublishDuplicateErrorSchema,
  PublishResponseSchema,
  normalizeEventDraftData,
} from "../src/index";

describe("EventSummarySchema", () => {
  it("parses a minimal happy-path fixture", () => {
    const fixture = {
      poster_id: "abc123",
      title: "Omar Souleyman",
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
      tags: null,
      event_type: null,
      poster_url: "https://cdn.example.com/a.jpg",
      poster_media: [],
      embed_urls: [],
      ticketing_url: null,
      recurrence_pattern: null,
      series_name: null,
      rejection_reason: null,
      rejection_details: null,
    };
    const parsed = EventSummarySchema.parse(fixture);
    expect(parsed.title).toBe("Omar Souleyman");
    expect(parsed.is_recurring).toBe(false);
  });
});

describe("CatalogResponseSchema & CityCatalogFeedSchema", () => {
  it("parses a catalog index payload", () => {
    const parsed = CatalogResponseSchema.parse({
      total_events: 42,
      total_cities: 1,
      mcp_url: "https://localpulse.nl/mcp",
      cities: [
        {
          city: "Amsterdam",
          slug: "amsterdam",
          country: "Netherlands",
          venue_count: 10,
          today_count: 3,
          tomorrow_count: 4,
          next_week_count: 15,
          upcoming_count: 42,
          json_url: "/amsterdam.json",
          ics_url: "/amsterdam.ics",
        },
      ],
    });
    expect(parsed.total_events).toBe(42);
    expect(parsed.cities[0]!.slug).toBe("amsterdam");
  });

  it("parses a city catalog feed payload", () => {
    const parsed = CityCatalogFeedSchema.parse({
      city: "Amsterdam",
      slug: "amsterdam",
      country: "Netherlands",
      venue_count: 10,
      total_upcoming: 0,
      json_url: "/amsterdam.json",
      ics_url: "/amsterdam.ics",
      events: [],
    });
    expect(parsed.total_upcoming).toBe(0);
  });
});

describe("EventDetailSchema", () => {
  it("parses a minimal happy-path fixture", () => {
    const fixture = {
      poster: {
        poster_id: "abc123",
        file_path: "gs://bucket/a.jpg",
        status: "compiled",
      },
      event: {
        event_id: 1,
        title: "Omar Souleyman",
        description: null,
        schedule: null,
        event_datetime: "2026-04-16T18:00:00+02:00",
        event_datetimes: null,
        performers: null,
        pricing: null,
        event_page_url: null,
        recurrence_pattern: null,
        series_name: null,
      },
      poster_url: "https://cdn.example.com/a.jpg",
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
    };
    const parsed = EventDetailSchema.parse(fixture);
    expect(parsed.event.event_id).toBe(1);
    expect(parsed.entities).toEqual([]);
  });
});

describe("EventDraftDataSchema", () => {
  it("parses a minimal happy-path fixture", () => {
    const fixture = {
      title: "Omar Souleyman",
      venue_name: "Melkweg",
      event_datetime_ranges: [{ start: "2027-05-21T20:00:00+02:00" }],
    };
    const parsed = EventDraftDataSchema.parse(fixture);
    expect(parsed.title).toBe("Omar Souleyman");
    expect(parsed.tags).toEqual([]);
  });

  it("normalizeEventDraftData lowercases event_type and null-ifies empty", () => {
    const parsed = EventDraftDataSchema.parse({
      title: "A",
      venue_name: "B",
      event_datetime_ranges: [{ start: "2026-04-16T18:00:00+02:00" }],
      event_type: "  CONCERT  ",
    });
    expect(normalizeEventDraftData(parsed).event_type).toBe("concert");
  });

  it("rejects stop < start on DateRange", () => {
    expect(() =>
      EventDraftDataSchema.parse({
        title: "A",
        venue_name: "B",
        event_datetime_ranges: [
          { start: "2026-04-16T22:00:00+02:00", stop: "2026-04-16T18:00:00+02:00" },
        ],
      }),
    ).toThrow();
  });

  it("FAILS without title (negative)", () => {
    expect(() =>
      EventDraftDataSchema.parse({
        venue_name: "Melkweg",
        event_datetime_ranges: [{ start: "2027-05-21T20:00:00+02:00" }],
      }),
    ).toThrow();
  });
});

describe("EventsQuerySchema", () => {
  it("accepts filter + offset query", () => {
    const parsed = EventsQuerySchema.parse({
      city: "amsterdam",
      kind: "concert",
      free: "true",
      date_from: "2026-05-01",
      date_to: "2026-05-31",
      limit: 250,
      offset: 500,
    });
    expect(parsed.limit).toBe(250);
    expect(parsed.offset).toBe(500);
  });
});

describe("EventPatchSchema", () => {
  it("distinguishes missing vs null on every patch field", () => {
    const cleared = EventPatchSchema.parse({ title: null });
    expect(cleared.title).toBeNull();
    const absent = EventPatchSchema.parse({});
    expect("title" in absent).toBe(false);
  });
});

describe("BatchEventDetailRequestSchema", () => {
  it("accepts up to 100 ids and rejects 101", () => {
    const ids = Array.from({ length: 50 }, (_, i) => `p${i}`);
    expect(BatchEventDetailRequestSchema.parse({ poster_ids: ids }).poster_ids).toHaveLength(50);
    const tooMany = Array.from({ length: 101 }, (_, i) => `p${i}`);
    expect(() => BatchEventDetailRequestSchema.parse({ poster_ids: tooMany })).toThrow();
  });
});

describe("Publish & Draft schemas", () => {
  it("parses a publish response and 409 duplicate error", () => {
    expect(
      PublishResponseSchema.parse({
        status: "ok",
        poster_id: "p1",
        event_url: "https://localpulse.nl/event/p1",
        is_duplicate: false,
      }).poster_id,
    ).toBe("p1");

    expect(
      PublishDuplicateErrorSchema.parse({
        detail: { code: "duplicate_event", details: { poster_id: "p42" } },
      }).detail.details.poster_id,
    ).toBe("p42");
  });

  it("parses a draft and draft media row", () => {
    expect(
      DraftSchema.parse({
        id: "d1",
        user_email: "a@b.c",
        created_at: "2026-04-16T10:00:00+02:00",
        updated_at: "2026-04-16T10:00:00+02:00",
      }).id,
    ).toBe("d1");

    expect(
      DraftMediaSchema.parse({
        id: "m1",
        draft_id: "d1",
        media_type: "image",
        storage_path: "path/to/file.jpg",
        preview_path: null,
        sort_order: 0,
        is_primary: true,
        media_url: "https://cdn.example.com/f.jpg",
        preview_url: null,
      }).is_primary,
    ).toBe(true);
  });
});

describe("Entity & Poster media schemas", () => {
  it("parses entity create/patch and poster media", () => {
    expect(
      EntityCreateSchema.parse({ name: "Omar", entity_type: "artist" }).entity_type,
    ).toBe("artist");
    expect(EntityPatchSchema.parse({ description: null }).description).toBeNull();
    expect(
      PosterMediaSchema.parse({
        id: "m1",
        poster_id: "p1",
        media_type: "image",
        sort_order: 0,
        is_primary: true,
        media_url: null,
        preview_url: null,
      }).id,
    ).toBe("m1");
  });
});

describe("MCP schemas", () => {
  it("parses a JSON-RPC request", () => {
    const parsed = JsonRpcRequestSchema.parse({
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: { name: "localpulse.events.list", arguments: { city: "amsterdam" } },
    });
    expect(parsed.method).toBe("tools/call");
  });

  it("CitiesListArgsSchema accepts empty object and rejects extra keys", () => {
    expect(CitiesListArgsSchema.parse({})).toEqual({});
    expect(() => CitiesListArgsSchema.parse({ foo: 1 })).toThrow();
  });

  it("EventsListArgsSchema: timezone requires time_intent", () => {
    expect(() =>
      EventsListArgsSchema.parse({ city: "amsterdam", timezone: "Europe/Amsterdam" }),
    ).toThrow();
  });

  it("EventDetailArgs defaults sections", () => {
    const parsed = EventDetailArgsSchema.parse({ poster_id: "abcdefgh" });
    expect(parsed.sections).toEqual(["event", "links"]);
  });
});

describe("Error envelope", () => {
  it("accepts string and structured detail", () => {
    expect(typeof ApiErrorEnvelopeSchema.parse({ detail: "not found" }).detail).toBe("string");
    expect(
      typeof ApiErrorEnvelopeSchema.parse({
        detail: { code: "duplicate", details: { poster_id: "p1" } },
      }).detail,
    ).toBe("object");
  });
});
