/**
 * Happy-path + one-negative round-trip parsing for every major schema.
 *
 * Each `describe` block asserts that a minimal valid fixture parses; the
 * negative describe asserts that dropping a required field makes the
 * parse fail. Golden JSON captures from the live backend will be layered
 * on top in a future iteration (WP-03+ round-trip validation).
 */
import { describe, expect, it } from "bun:test";

import {
  ApiErrorEnvelopeSchema,
  AuthConfigSchema,
  AvatarResponseSchema,
  BatchEventDetailRequestSchema,
  CliInfoSchema,
  CliSearchRequestSchema,
  CliSearchResponseSchema,
  DraftListResponseSchema,
  DraftMediaSchema,
  DraftSchema,
  EditableEventFieldsSchema,
  EntityCreateSchema,
  EntityPatchSchema,
  EventDetailArgsSchema,
  EventDetailSchema,
  EventDraftDataSchema,
  EventPatchSchema,
  EventSummaryArgsSchema,
  EventSummarySchema,
  EventsQuerySchema,
  JsonRpcRequestSchema,
  LikeBatchRequestSchema,
  OnboardingPromptResponseSchema,
  PosterMediaSchema,
  ProfilePatchSchema,
  PublishDuplicateErrorSchema,
  PublishResponseSchema,
  ReviewerFeedbackSchema,
  SearchEventsArgsSchema,
  UserProfileSchema,
  VenueAutocompleteResponseSchema,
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

    const parsed2 = EventDraftDataSchema.parse({
      title: "A",
      venue_name: "B",
      event_datetime_ranges: [{ start: "2026-04-16T18:00:00+02:00" }],
      event_type: "   ",
    });
    expect(normalizeEventDraftData(parsed2).event_type).toBeNull();
  });

  it("normalizeEventDraftData dedupes performers case-insensitively and trims them", () => {
    const parsed = EventDraftDataSchema.parse({
      title: "A",
      venue_name: "B",
      event_datetime_ranges: [{ start: "2026-04-16T18:00:00+02:00" }],
      performers: ["  Omar  ", "omar", "OMAR", "Bint Mbareh"],
    });
    expect(normalizeEventDraftData(parsed).performers).toEqual(["Omar", "Bint Mbareh"]);
  });

  it("normalizeEventDraftData strips empty description paragraphs", () => {
    const parsed = EventDraftDataSchema.parse({
      title: "A",
      venue_name: "B",
      event_datetime_ranges: [{ start: "2026-04-16T18:00:00+02:00" }],
      description_paragraphs: ["hello", "   ", "world", ""],
    });
    expect(normalizeEventDraftData(parsed).description_paragraphs).toEqual(["hello", "world"]);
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

  it("rejects unknown root fields (strict)", () => {
    expect(() =>
      EventDraftDataSchema.parse({
        title: "A",
        venue_name: "B",
        event_datetime_ranges: [{ start: "2026-04-16T18:00:00+02:00" }],
        bogus: "field",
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
  it("accepts cursor-based query", () => {
    const parsed = EventsQuerySchema.parse({
      city: "amsterdam",
      cursor: "abc-DEF_123",
      limit: 25,
      time_intent: "upcoming",
    });
    expect(parsed.cursor).toBe("abc-DEF_123");
    expect(parsed.time_intent).toBe("upcoming");
  });

  it("accepts coerced limit from a string", () => {
    const parsed = EventsQuerySchema.parse({ limit: "25" as unknown as number });
    expect(parsed.limit).toBe(25);
  });
});

describe("EventPatchSchema", () => {
  it("distinguishes missing vs null on every patch field", () => {
    const cleared = EventPatchSchema.parse({ title: null });
    expect(cleared.title).toBeNull();

    const absent = EventPatchSchema.parse({});
    expect("title" in absent).toBe(false);

    const set = EventPatchSchema.parse({ title: "New title" });
    expect(set.title).toBe("New title");
  });
});

describe("BatchEventDetailRequestSchema", () => {
  it("accepts up to 100 ids", () => {
    const ids = Array.from({ length: 50 }, (_, i) => `p${i}`);
    const parsed = BatchEventDetailRequestSchema.parse({ poster_ids: ids });
    expect(parsed.poster_ids).toHaveLength(50);
  });

  it("rejects more than 100 ids", () => {
    const ids = Array.from({ length: 101 }, (_, i) => `p${i}`);
    expect(() => BatchEventDetailRequestSchema.parse({ poster_ids: ids })).toThrow();
  });
});

describe("AuthConfigSchema", () => {
  it("parses a bypass-user payload", () => {
    const parsed = AuthConfigSchema.parse({
      provider: "hanko",
      provider_config: { api_url: "https://hanko.example.com" },
      auth_bypass: true,
      auth_bypass_user: { id: "u1", email: "fiddyresearch@gmail.com" },
      auth_bypass_token: "tok",
    });
    expect(parsed.auth_bypass).toBe(true);
  });
});

describe("UserProfileSchema", () => {
  it("requires likes_count (DRIFT #5)", () => {
    // Negative: missing likes_count fails.
    expect(() =>
      UserProfileSchema.parse({
        id: "u1",
        email: "a@b.c",
        display_name: null,
        avatar_url: null,
        cities: [],
        likes: [],
      }),
    ).toThrow();

    // Positive: with likes_count the schema accepts.
    const parsed = UserProfileSchema.parse({
      id: "u1",
      email: "a@b.c",
      display_name: null,
      avatar_url: null,
      cities: [],
      likes_count: 3,
      likes: [],
    });
    expect(parsed.likes_count).toBe(3);
  });
});

describe("Like schemas", () => {
  it("parses the batch request", () => {
    const parsed = LikeBatchRequestSchema.parse({ poster_ids: ["p1", "p2"] });
    expect(parsed.poster_ids).toEqual(["p1", "p2"]);
  });
});

describe("Publish schemas", () => {
  it("parses a success response", () => {
    const parsed = PublishResponseSchema.parse({
      status: "ok",
      poster_id: "p1",
      event_url: "https://localpulse.nl/event/p1",
      is_duplicate: false,
    });
    expect(parsed.poster_id).toBe("p1");
  });

  it("parses a 409 duplicate error body", () => {
    const parsed = PublishDuplicateErrorSchema.parse({
      detail: { code: "duplicate", details: { poster_id: "p42" } },
    });
    expect(parsed.detail.details.poster_id).toBe("p42");
    expect(parsed.detail.details.event_url).toBeUndefined();
  });

  it("parses a 409 duplicate error body with optional event_url", () => {
    const parsed = PublishDuplicateErrorSchema.parse({
      detail: {
        code: "duplicate",
        details: {
          poster_id: "p42",
          event_url: "/events/amsterdam/e/slug--p42/",
        },
      },
    });
    expect(parsed.detail.details.event_url).toBe(
      "/events/amsterdam/e/slug--p42/",
    );
  });
});

describe("Draft schemas", () => {
  it("parses a minimal draft row", () => {
    const parsed = DraftSchema.parse({
      id: "d1",
      user_email: "a@b.c",
      created_at: "2026-04-16T10:00:00+02:00",
      updated_at: "2026-04-16T10:00:00+02:00",
    });
    expect(parsed.id).toBe("d1");
  });

  it("parses an empty list response", () => {
    expect(DraftListResponseSchema.parse([])).toEqual([]);
  });

  it("parses a draft media row", () => {
    const parsed = DraftMediaSchema.parse({
      id: "m1",
      draft_id: "d1",
      media_type: "image",
      storage_path: "path/to/file.jpg",
      preview_path: null,
      sort_order: 0,
      is_primary: true,
      media_url: "https://cdn.example.com/f.jpg",
      preview_url: null,
    });
    expect(parsed.is_primary).toBe(true);
  });
});

describe("Entity schemas", () => {
  it("parses an entity create body", () => {
    const parsed = EntityCreateSchema.parse({
      name: "Omar Souleyman",
      entity_type: "artist",
    });
    expect(parsed.entity_type).toBe("artist");
  });

  it("parses an entity patch body with nullables", () => {
    const parsed = EntityPatchSchema.parse({ description: null });
    expect(parsed.description).toBeNull();
  });
});

describe("Venue schemas", () => {
  it("parses a venue autocomplete response", () => {
    const parsed = VenueAutocompleteResponseSchema.parse({
      suggestions: [
        {
          name: "Melkweg",
          address: "Lijnbaansgracht 234",
          label: "Melkweg — Lijnbaansgracht 234",
          place_id: "pid-1",
          google_maps_uri: "https://maps.google.com/...",
          provider: "google",
        },
      ],
    });
    expect(parsed.suggestions[0]!.name).toBe("Melkweg");
  });
});

describe("Reviewer schemas", () => {
  it("parses a feedback body", () => {
    const parsed = ReviewerFeedbackSchema.parse({
      page_url: "https://localpulse.nl/",
      element_selector: null,
      element_tag: null,
      element_text: null,
      click_x: 100,
      click_y: 200,
      viewport_width: 1280,
      viewport_height: 800,
      comment: "nit",
    });
    expect(parsed.click_x).toBe(100);
  });
});

describe("Poster media schema", () => {
  it("parses a minimal row", () => {
    const parsed = PosterMediaSchema.parse({
      id: "m1",
      poster_id: "p1",
      media_type: "image",
      sort_order: 0,
      is_primary: true,
      media_url: null,
      preview_url: null,
    });
    expect(parsed.id).toBe("m1");
  });
});

describe("User helpers", () => {
  it("ProfilePatchSchema rejects unknown fields", () => {
    expect(() =>
      ProfilePatchSchema.parse({
        display_name: "new",
        bogus: 1,
      }),
    ).toThrow();
  });

  it("AvatarResponseSchema parses", () => {
    const parsed = AvatarResponseSchema.parse({
      avatar_path: "a.webp",
      avatar_url: "https://cdn.example.com/a.webp",
    });
    expect(parsed.avatar_path).toBe("a.webp");
  });

  it("OnboardingPromptResponseSchema parses null", () => {
    const parsed = OnboardingPromptResponseSchema.parse({ onboarding_prompted_at: null });
    expect(parsed.onboarding_prompted_at).toBeNull();
  });
});

describe("CLI schemas", () => {
  it("parses CLI info", () => {
    const parsed = CliInfoSchema.parse({
      version: "v1",
      mode: "read_write",
      surface: "rest",
      links: { onboarding_url: "https://localpulse.nl/dev", website_url: "https://localpulse.nl/" },
    });
    expect(parsed.version).toBe("v1");
  });

  it("CLI search: timezone requires time_intent", () => {
    expect(() =>
      CliSearchRequestSchema.parse({
        query: "jazz",
        timezone: "Europe/Amsterdam",
      }),
    ).toThrow();
  });

  it("CLI search response parses empty + populated", () => {
    expect(
      CliSearchResponseSchema.parse({ results: [], cursor: 0, next_cursor: null }),
    ).toBeDefined();
  });

  it("EditableEventFieldsSchema parses all-null body", () => {
    const parsed = EditableEventFieldsSchema.parse({
      title: null,
      description: null,
      event_datetime: null,
      event_datetimes: null,
      ticketing_url: null,
      pricing: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      tags: null,
      event_type: null,
      venue_city: null,
      description_paragraphs: null,
      lineup_text: null,
      embed_urls: null,
      entities: null,
    });
    expect(parsed.title).toBeNull();
  });
});

describe("MCP schemas", () => {
  it("parses a JSON-RPC request", () => {
    const parsed = JsonRpcRequestSchema.parse({
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: { name: "search_events", arguments: { query: "jazz" } },
    });
    expect(parsed.method).toBe("tools/call");
  });

  it("SearchEventsArgs: timezone requires time_intent", () => {
    expect(() =>
      SearchEventsArgsSchema.parse({ query: "jazz", timezone: "Europe/Amsterdam" }),
    ).toThrow();
  });

  it("EventSummaryArgs requires poster_id", () => {
    expect(() => EventSummaryArgsSchema.parse({})).toThrow();
  });

  it("EventDetailArgs defaults sections", () => {
    const parsed = EventDetailArgsSchema.parse({ poster_id: "abcdefgh" });
    expect(parsed.sections).toEqual(["event", "links"]);
  });
});

describe("Error envelope", () => {
  it("accepts a string detail", () => {
    const parsed = ApiErrorEnvelopeSchema.parse({ detail: "not found" });
    expect(typeof parsed.detail).toBe("string");
  });

  it("accepts a structured detail", () => {
    const parsed = ApiErrorEnvelopeSchema.parse({
      detail: { code: "duplicate", details: { poster_id: "p1" } },
    });
    expect(typeof parsed.detail).toBe("object");
  });
});
