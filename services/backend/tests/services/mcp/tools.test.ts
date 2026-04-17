/**
 * Tool-dispatch integration tests — verify each of the three tools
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
  test("happy path returns compact cards in structuredContent", async () => {
    searchEventsMock.mockImplementation(async () => [
      {
        poster_id: "poster-xyz-01",
        title: "Jazz Night",
        event_datetime: "2026-05-01T20:00:00+02:00",
        venue_name: "Paradiso",
        venue_city: "Amsterdam",
        tags: ["jazz", "live"],
        poster_url: "/posters/x.jpg",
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
          results: Array<{ poster_id: string; title: string; genres: string[] }>;
          cursor: number;
          next_cursor: number | null;
        };
        content: Array<{ type: string; text: string }>;
        isError: boolean;
      };
    };
    expect(body.result.isError).toBe(false);
    expect(body.result.structuredContent.results).toHaveLength(1);
    expect(body.result.structuredContent.results[0]!.title).toBe("Jazz Night");
    expect(body.result.structuredContent.results[0]!.genres).toEqual([
      "jazz",
      "live",
    ]);
    expect(body.result.structuredContent.cursor).toBe(0);
    expect(body.result.content[0]).toEqual({
      type: "text",
      text: "1 event found",
    });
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

describe("tools/call — localpulse.events.get_summary", () => {
  test("missing poster_id → missing_required_field", async () => {
    const outcome = await dispatchJsonRpc(
      toolCall(3, "localpulse.events.get_summary", {}),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as {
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

  test("null detail → -32004 event_not_found", async () => {
    getEventDetailMock.mockImplementation(async () => null);
    const outcome = await dispatchJsonRpc(
      toolCall(4, "localpulse.events.get_summary", {
        poster_id: "poster-none-42",
      }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as {
      error: { code: number; message: string; data: { error_code: string } };
    };
    expect(body.error.code).toBe(-32004);
    expect(body.error.message).toBe("Event not found");
    expect(body.error.data.error_code).toBe("event_not_found");
  });

  test("happy path emits summary shape + 'Event: {title}' text", async () => {
    getEventDetailMock.mockImplementation(async () => ({
      poster: { poster_id: "poster-xyz-01", status: "enriched" },
      event: {
        event_id: 1,
        title: "Jazz Night",
        event_datetime: "2026-05-01T20:00:00+02:00",
        event_page_url: null,
      },
      poster_url: "/posters/x.jpg",
      poster_media: [],
      entities: [],
      venue_name: "Paradiso",
      venue_city: "Amsterdam",
      venue_maps_url: null,
    }));
    const outcome = await dispatchJsonRpc(
      toolCall(5, "localpulse.events.get_summary", {
        poster_id: "poster-xyz-01",
      }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as {
      result: {
        structuredContent: {
          poster_id: string;
          title: string;
          venue_city: string;
          frontend_url: string;
          location: null;
        };
        content: Array<{ text: string }>;
      };
    };
    expect(body.result.structuredContent.title).toBe("Jazz Night");
    expect(body.result.structuredContent.venue_city).toBe("Amsterdam");
    expect(body.result.structuredContent.location).toBeNull();
    expect(body.result.structuredContent.frontend_url).toMatch(
      /^https:\/\/localpulse\.nl\/events\//,
    );
    expect(body.result.content[0]!.text).toBe("Event: Jazz Night");
  });
});

describe("tools/call — localpulse.events.get_detail", () => {
  test("sections filter respected", async () => {
    getEventDetailMock.mockImplementation(async () => ({
      poster: { poster_id: "poster-xyz-01", status: "enriched" },
      event: {
        event_id: 1,
        title: "Jazz Night",
        event_datetime: null,
        event_page_url: "https://venue.example/event/42",
      },
      poster_url: "/posters/x.jpg",
      poster_media: [{ url: "/m/1" }],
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
          sections: Record<string, unknown>;
          available_sections: string[];
        };
        content: Array<{ text: string }>;
      };
    };
    const { sections } = body.result.structuredContent;
    expect(Object.keys(sections)).toEqual(["event", "links"]);
    expect((sections.links as { event_page_url: string }).event_page_url).toBe(
      "https://venue.example/event/42",
    );
    expect(body.result.structuredContent.available_sections).toEqual([
      "event",
      "poster",
      "media",
      "links",
    ]);
    expect(body.result.content[0]!.text).toBe("Event: Jazz Night");
  });

  test("enum violation on sections → invalid_enum_value", async () => {
    const outcome = await dispatchJsonRpc(
      toolCall(7, "localpulse.events.get_detail", {
        poster_id: "poster-xyz-01",
        sections: ["bogus"],
      }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as {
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
