/**
 * Tool-dispatch integration tests — verify each of the two tools
 * wires through tools/call to the WP-05 read-service surface and emits
 * the envelope bytes external agents depend on.
 *
 * The read-service is mocked so we don't need Postgres; the focus is on
 *   - `structuredContent` shape per tool,
 *   - `content[0].text` per-tool rendering,
 *   - validation-error codes on missing/enum args,
 *   - `-32601 Unknown tool` on unregistered names,
 *   - `-32004 Event not found` on null detail lookups.
 */
import { afterAll, beforeAll, describe, expect, mock, test } from "bun:test";

import { resetSettingsForTesting } from "../../../src/config/env";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.SITE_URL = "https://localpulse.nl";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

mock.module("../../../src/db/pool", () => ({
  getPool: () => ({}),
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

const searchEventsMock = mock(async (_args: unknown) => [] as unknown[]);
const getEventDetailMock = mock(async (_args: unknown) => null as unknown);
const getEventSummaryMock = mock(async (_args: unknown) => null as unknown);
const getEventBySlugMock = mock(async (_args: unknown) => null as unknown);
const getEventsBatchMock = mock(
  async (_args: unknown) => ({}) as Record<string, unknown>,
);

mock.module("../../../src/services/events/read-service", () => ({
  searchEvents: searchEventsMock,
  getEventDetail: getEventDetailMock,
  getEventSummary: getEventSummaryMock,
  getEventBySlug: getEventBySlugMock,
  getEventsBatch: getEventsBatchMock,
}));

const { dispatchJsonRpc } = await import(
  "../../../src/services/mcp/dispatcher"
);

function toolCall(
  id: number,
  name: string,
  args: Record<string, unknown>,
): string {
  return JSON.stringify({
    jsonrpc: "2.0",
    id,
    method: "tools/call",
    params: { name, arguments: args },
  });
}

describe("tools/call — localpulse.search.events", () => {
  test("happy path returns MCP Cards in structuredContent", async () => {
    searchEventsMock.mockImplementation(async () => [
      {
        poster_id: "poster-xyz-01",
        title: "Jazz Night",
        event_datetime: "2026-05-01T20:00:00+02:00",
        venue_name: "Paradiso",
        venue_city: "Amsterdam",
        tags: ["jazz", "live"],
        pricing: null,
        ticketing_url: null,
        embed_urls: [],
        poster_url: "/posters/x.jpg",
        poster_media: [],
      },
    ]);
    const outcome = await dispatchJsonRpc(
      toolCall(1, "localpulse.search.events", { query: "jazz", limit: 5 }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    expect(outcome.status).toBe(200);
    const body = outcome.body as {
      result: {
        structuredContent: {
          results: Array<{
            poster_id: string;
            title: string;
            tags: string[];
            previews: string[];
            has_more_previews: boolean;
            ticketing_url: string | null;
            pricing: Record<string, unknown> | null;
          }>;
          cursor: number;
          next_cursor: number | null;
        };
        content: Array<{ type: string; text: string }>;
        isError: boolean;
      };
    };
    expect(body.result.isError).toBe(false);
    expect(body.result.structuredContent.results).toHaveLength(1);
    const card = body.result.structuredContent.results[0]!;
    expect(card.title).toBe("Jazz Night");
    expect(card.tags).toEqual(["jazz", "live"]);
    expect(card.previews).toEqual([]);
    expect(card.has_more_previews).toBe(false);
    expect(card.ticketing_url).toBeNull();
    expect(card.pricing).toBeNull();
    expect(body.result.structuredContent.cursor).toBe(0);
    expect(body.result.content[0]).toEqual({
      type: "text",
      text: "1 event found",
    });
  });

  test("card has no legacy `location` or `genres` field", async () => {
    searchEventsMock.mockImplementation(async () => [
      {
        poster_id: "poster-xyz-02",
        title: "Test",
        event_datetime: null,
        venue_name: null,
        venue_city: null,
        tags: [],
        pricing: null,
        ticketing_url: null,
        embed_urls: [],
        poster_url: "",
        poster_media: [],
      },
    ]);
    const outcome = await dispatchJsonRpc(
      toolCall(9, "localpulse.search.events", { query: "x", limit: 1 }),
    );
    if (outcome.kind !== "response") throw new Error("unreachable");
    const body = outcome.body as {
      result: {
        structuredContent: { results: Array<Record<string, unknown>> };
      };
    };
    const card = body.result.structuredContent.results[0]!;
    expect(card).not.toHaveProperty("location");
    expect(card).not.toHaveProperty("genres");
  });

  test("previews cap at 3 + has_more_previews=true on overflow", async () => {
    searchEventsMock.mockImplementation(async () => [
      {
        poster_id: "poster-xyz-03",
        title: "Multi",
        event_datetime: null,
        venue_name: null,
        venue_city: null,
        tags: [],
        pricing: null,
        ticketing_url: null,
        embed_urls: [
          { url: "https://a", platform: "bandcamp" },
          { url: "https://b", platform: "bandcamp" },
          { url: "https://c", platform: "bandcamp" },
          { url: "https://d", platform: "bandcamp" },
        ],
        poster_url: "",
        poster_media: [],
      },
    ]);
    const outcome = await dispatchJsonRpc(
      toolCall(10, "localpulse.search.events", { query: "x", limit: 1 }),
    );
    if (outcome.kind !== "response") throw new Error("unreachable");
    const body = outcome.body as {
      result: {
        structuredContent: {
          results: Array<{ previews: string[]; has_more_previews: boolean }>;
        };
      };
    };
    const card = body.result.structuredContent.results[0]!;
    expect(card.previews).toEqual(["https://a", "https://b", "https://c"]);
    expect(card.has_more_previews).toBe(true);
  });

  test("limit=0 → validation error -32602 with invalid_length", async () => {
    const outcome = await dispatchJsonRpc(
      toolCall(2, "localpulse.search.events", { limit: 0 }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as {
      error: { code: number; message: string; data: Record<string, unknown> };
    };
    expect(body.error.code).toBe(-32602);
    expect(body.error.message).toBe("Invalid tool arguments");
    expect(body.error.data.error_code).toBe("invalid_tool_arguments");
    expect(body.error.data.tool_name).toBe("localpulse.search.events");
  });
});

describe("tools/call — localpulse.events.get_detail", () => {
  test("missing poster_id → missing_required_field", async () => {
    const outcome = await dispatchJsonRpc(
      toolCall(3, "localpulse.events.get_detail", {}),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as unknown as {
      error: {
        code: number;
        data: { validation_errors: Array<{ field: string; code: string }> };
      };
    };
    expect(body.error.code).toBe(-32602);
    expect(body.error.data.validation_errors[0]!.field).toBe("poster_id");
    expect(body.error.data.validation_errors[0]!.code).toBe(
      "missing_required_field",
    );
  });

  test("null detail → -32004 event_not_found (with teaching message)", async () => {
    getEventDetailMock.mockImplementation(async () => null);
    const outcome = await dispatchJsonRpc(
      toolCall(4, "localpulse.events.get_detail", {
        poster_id: "poster-none-42",
      }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as unknown as {
      error: { code: number; message: string; data: { error_code: string } };
    };
    expect(body.error.code).toBe(-32004);
    expect(body.error.message).toContain("Event not found");
    expect(body.error.message).toContain("localpulse.search.events");
    expect(body.error.data.error_code).toBe("event_not_found");
  });

  test("sections filter projects event + links via MCP-owned shapes", async () => {
    getEventDetailMock.mockImplementation(async () => ({
      poster: {
        poster_id: "poster-xyz-01",
        file_path: null,
        status: "enriched",
        tags: null,
        user_provided_urls: null,
        ticketing_url: "https://shop.example.com/abc",
        enriched_at: null,
      },
      event: {
        event_id: 1,
        title: "Jazz Night",
        description: null,
        schedule: null,
        event_datetime: null,
        event_datetimes: null,
        event_datetime_ranges: null,
        performers: null,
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
        event_type: null,
        description_paragraphs: null,
        tags: null,
        lineup_text: null,
        embed_urls: null,
      },
      poster_url: "/posters/x.jpg",
      poster_media: [],
      entities: [],
      venue_name: "Paradiso",
      venue_city: "Amsterdam",
      venue_maps_url: null,
    }));
    const outcome = await dispatchJsonRpc(
      toolCall(6, "localpulse.events.get_detail", {
        poster_id: "poster-xyz-01",
        sections: ["event", "links"],
      }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as {
      result: {
        structuredContent: {
          poster_id: string;
          sections: Record<string, Record<string, unknown>>;
          available_sections: string[];
        };
        content: Array<{ text: string }>;
      };
    };
    const { sections } = body.result.structuredContent;
    expect(Object.keys(sections)).toEqual(["event", "links"]);
    expect(sections.links!.frontend_url).toMatch(/^https:\/\/localpulse\.nl/);
    expect(sections.links!.ticketing_url).toBe(
      "https://shop.example.com/abc",
    );
    expect(sections.event!).toHaveProperty("end_datetime");
    expect(sections.event!).toHaveProperty("venue");
    expect(body.result.structuredContent.available_sections).toEqual([
      "event",
      "entities",
      "media",
      "links",
    ]);
    expect(body.result.content[0]!.text).toBe("Event: Jazz Night");
  });

  test("entities section returns {entity_id, name, role} rows", async () => {
    getEventDetailMock.mockImplementation(async () => ({
      poster: {
        poster_id: "poster-xyz-01",
        file_path: null,
        status: "enriched",
        tags: null,
        user_provided_urls: null,
        ticketing_url: null,
        enriched_at: null,
      },
      event: {
        event_id: 1,
        title: "Jazz Night",
        description: null,
        schedule: null,
        event_datetime: null,
        event_datetimes: null,
        event_datetime_ranges: null,
        performers: null,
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
        event_type: null,
        description_paragraphs: null,
        tags: null,
        lineup_text: null,
        embed_urls: null,
      },
      poster_url: "/posters/x.jpg",
      poster_media: [],
      entities: [
        {
          entity_id: 7,
          name: "Artist One",
          entity_type: "performer",
          description: null,
          event_role: "headliner",
          links: null,
        },
      ],
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
    }));
    const outcome = await dispatchJsonRpc(
      toolCall(11, "localpulse.events.get_detail", {
        poster_id: "poster-xyz-01",
        sections: ["entities"],
      }),
    );
    if (outcome.kind !== "response") throw new Error("unreachable");
    const body = outcome.body as {
      result: { structuredContent: { sections: Record<string, unknown> } };
    };
    expect(body.result.structuredContent.sections.entities).toEqual([
      { entity_id: 7, name: "Artist One", role: "headliner" },
    ]);
  });

  test("media previews cap at 20 + has_more_previews=true on overflow (detail parity with Card)", async () => {
    // Regression (Codex P2 on PR #137): `toMediaSection` silently
    // capped previews at MEDIA_PREVIEWS_CAP=20 without emitting a
    // `has_more_previews` flag, so agents reading Detail couldn't
    // detect truncation the way they can on the Card. The Detail
    // payload must match the Card's truncation signal.
    const embeds = Array.from({ length: 25 }, (_, i) => ({
      url: `https://preview-${i}.example.com/track`,
      platform: "bandcamp",
    }));
    getEventDetailMock.mockImplementation(async () => ({
      poster: {
        poster_id: "poster-xyz-02",
        file_path: null,
        status: "enriched",
        tags: null,
        user_provided_urls: null,
        ticketing_url: null,
        enriched_at: null,
      },
      event: {
        event_id: 2,
        title: "Overflow Night",
        description: null,
        schedule: null,
        event_datetime: null,
        event_datetimes: null,
        event_datetime_ranges: null,
        performers: null,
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
        event_type: null,
        description_paragraphs: null,
        tags: null,
        lineup_text: null,
        embed_urls: embeds,
      },
      poster_url: "/posters/x.jpg",
      poster_media: [],
      entities: [],
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
    }));
    const outcome = await dispatchJsonRpc(
      toolCall(12, "localpulse.events.get_detail", {
        poster_id: "poster-xyz-02",
        sections: ["media"],
      }),
    );
    if (outcome.kind !== "response") throw new Error("unreachable");
    const body = outcome.body as {
      result: {
        structuredContent: {
          sections: {
            media: { previews: string[]; has_more_previews: boolean };
          };
        };
      };
    };
    const media = body.result.structuredContent.sections.media;
    expect(media.previews).toHaveLength(20);
    expect(media.has_more_previews).toBe(true);
  });

  test("media has_more_previews=false when embed count is at or below cap", async () => {
    getEventDetailMock.mockImplementation(async () => ({
      poster: {
        poster_id: "poster-xyz-04",
        file_path: null,
        status: "enriched",
        tags: null,
        user_provided_urls: null,
        ticketing_url: null,
        enriched_at: null,
      },
      event: {
        event_id: 4,
        title: "Under Cap",
        description: null,
        schedule: null,
        event_datetime: null,
        event_datetimes: null,
        event_datetime_ranges: null,
        performers: null,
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
        event_type: null,
        description_paragraphs: null,
        tags: null,
        lineup_text: null,
        embed_urls: [{ url: "https://a.example", platform: "bandcamp" }],
      },
      poster_url: "/posters/x.jpg",
      poster_media: [],
      entities: [],
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
    }));
    const outcome = await dispatchJsonRpc(
      toolCall(13, "localpulse.events.get_detail", {
        poster_id: "poster-xyz-04",
        sections: ["media"],
      }),
    );
    if (outcome.kind !== "response") throw new Error("unreachable");
    const body = outcome.body as {
      result: {
        structuredContent: {
          sections: {
            media: { previews: string[]; has_more_previews: boolean };
          };
        };
      };
    };
    const media = body.result.structuredContent.sections.media;
    expect(media.previews).toEqual(["https://a.example"]);
    expect(media.has_more_previews).toBe(false);
  });

  test("enum violation on sections rejects dropped `poster` section", async () => {
    const outcome = await dispatchJsonRpc(
      toolCall(7, "localpulse.events.get_detail", {
        poster_id: "poster-xyz-01",
        sections: ["poster"],
      }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as unknown as {
      error: {
        code: number;
        data: { validation_errors: Array<{ code: string; field: string }> };
      };
    };
    expect(body.error.code).toBe(-32602);
    expect(body.error.data.validation_errors[0]!.code).toBe(
      "invalid_enum_value",
    );
    expect(body.error.data.validation_errors[0]!.field).toBe("sections[0]");
  });
});

describe("tools/call — localpulse.events.get_summary is gone", () => {
  test("returns -32601 Unknown tool", async () => {
    const outcome = await dispatchJsonRpc(
      toolCall(8, "localpulse.events.get_summary", { poster_id: "x" }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as {
      error: { code: number; message: string };
    };
    expect(body.error.code).toBe(-32601);
    expect(body.error.message).toBe(
      "Unknown tool: localpulse.events.get_summary",
    );
  });
});

describe("tools/call — unregistered tool", () => {
  test("returns -32601 Unknown tool", async () => {
    const outcome = await dispatchJsonRpc(
      toolCall(8, "localpulse.unknown", {}),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as {
      error: { code: number; message: string };
    };
    expect(body.error.code).toBe(-32601);
    expect(body.error.message).toBe("Unknown tool: localpulse.unknown");
  });
});
