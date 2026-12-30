import { afterAll, beforeAll, beforeEach, describe, expect, mock, test } from "bun:test";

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

const listEventsMock = mock(async (_args: unknown) => [] as unknown[]);
const getCatalogMock = mock(async (_args: unknown) => ({
  total_events: 0,
  total_cities: 0,
  mcp_url: "https://localpulse.nl/mcp",
  cities: [] as unknown[],
}));
const getEventDetailMock = mock(async (_args: unknown) => null as unknown);

mock.module("../../../src/services/events/read-service", () => ({
  listEvents: listEventsMock,
  getCatalog: getCatalogMock,
  getEventDetail: getEventDetailMock,
  listPastEvents: async () => [],
  getEventBySlug: async () => null,
  getEventsBatch: async () => ({}),
  getCityCounts: async () => [],
  getCityCatalogFeed: async () => null,
}));

const { dispatchJsonRpc } = await import(
  "../../../src/services/mcp/dispatcher"
);

beforeEach(() => {
  listEventsMock.mockClear();
  getCatalogMock.mockClear();
  getEventDetailMock.mockClear();
});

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

describe("tools/call — localpulse.cities.list", () => {
  test("returns cities and total_events", async () => {
    getCatalogMock.mockImplementation(async () => ({
      total_events: 215,
      total_cities: 1,
      mcp_url: "https://localpulse.nl/mcp",
      cities: [
        {
          city: "Amsterdam",
          slug: "amsterdam",
          country: "Netherlands",
          venue_count: 42,
          today_count: 10,
          tomorrow_count: 12,
          next_week_count: 80,
          upcoming_count: 215,
          json_url: "/amsterdam.json",
          ics_url: "/amsterdam.ics",
        },
      ],
    }));

    const outcome = await dispatchJsonRpc(
      toolCall(1, "localpulse.cities.list", {}),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    expect(outcome.status).toBe(200);
    const body = outcome.body as {
      result: {
        structuredContent: {
          cities: Array<{ slug: string; upcoming_count: number; json_url: string; ics_url: string }>;
          total_events: number;
        };
        content: Array<{ text: string }>;
      };
    };
    expect(body.result.structuredContent.total_events).toBe(215);
    expect(body.result.structuredContent.cities).toHaveLength(1);
    expect(body.result.structuredContent.cities[0]!.json_url).toBe("/amsterdam.json");
    expect(body.result.content[0]!.text).toContain("1 city");
    expect(body.result.content[0]!.text).toContain('"city":"Amsterdam"');
  });
});

describe("tools/call — localpulse.events.list", () => {
  test("fetches >163 items in a single call and passes SQL limit+1 + offset directly", async () => {
    const items = Array.from({ length: 251 }, (_, i) => ({
      poster_id: `poster-${String(i).padStart(4, "0")}`,
      title: `Event ${i}`,
      event_datetime: "2026-06-01T20:00:00+02:00",
      venue_name: "Paradiso",
      venue_city: "Amsterdam",
      tags: ["live"],
      pricing: { free: true, amount: 0, currency: "EUR" },
      ticketing_url: null,
      embed_urls: [],
      poster_url: "/posters/x.jpg",
      poster_media: [],
    }));
    listEventsMock.mockImplementation(async () => items);

    const outcome = await dispatchJsonRpc(
      toolCall(2, "localpulse.events.list", {
        city: "amsterdam",
        kind: "concert",
        free: true,
        limit: 250,
        offset: 500,
      }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    expect(outcome.status).toBe(200);

    const callArg = listEventsMock.mock.calls[0]![0] as {
      limit: number;
      offset: number;
      city: string;
      event_type: string;
      free: boolean;
    };
    expect(callArg.limit).toBe(251);
    expect(callArg.offset).toBe(500);
    expect(callArg.city).toBe("amsterdam");
    expect(callArg.event_type).toBe("concert");
    expect(callArg.free).toBe(true);

    const body = outcome.body as {
      result: {
        structuredContent: {
          results: unknown[];
          offset: number;
          limit: number;
          next_offset: number | null;
        };
      };
    };
    expect(body.result.structuredContent.results).toHaveLength(250);
    expect(body.result.structuredContent.offset).toBe(500);
    expect(body.result.structuredContent.limit).toBe(250);
    expect(body.result.structuredContent.next_offset).toBe(750);
  });

  test("text content carries every event for clients that ignore structuredContent", async () => {
    const base = {
      event_datetime: "2027-01-07T20:00:00.000Z",
      start_time_unknown: false,
      venue_name: "TivoliVredenburg",
      venue_city: "Utrecht",
      tags: ["jazz", "live", "free", "fourth"],
      ticketing_url: null,
      embed_urls: [],
      poster_url: "/posters/x.jpg",
      poster_media: [],
    };
    listEventsMock.mockImplementation(async () => [
      { ...base, poster_id: "poster-text-0001", title: "Ultra\nJazz", pricing: { free: true } },
      {
        ...base,
        poster_id: "poster-text-0002",
        title: "Quintet",
        event_datetime: "2027-01-31",
        start_time_unknown: true,
        pricing: { free: false, min: 13.5, max: 27, currency: "EUR" },
      },
      { ...base, poster_id: "poster-text-0003", title: "Next page", pricing: null },
    ]);
    const outcome = await dispatchJsonRpc(
      toolCall(6, "localpulse.events.list", { city: "utrecht", limit: 2 }),
    );
    if (outcome.kind !== "response") throw new Error("expected a response");
    const { result } = outcome.body as {
      result: {
        structuredContent: { results: Array<{ frontend_url: string }> };
        content: Array<{ text: string }>;
      };
    };
    const [first, second] = result.structuredContent.results;
    expect(result.content[0]!.text.split("\n")).toEqual([
      "2 events returned",
      "Format: title | start (ISO 8601; Z means UTC) | venue, city | price | tags | link",
      `Ultra Jazz | 2027-01-07T20:00:00.000Z | TivoliVredenburg, Utrecht | free | jazz, live, free | ${first!.frontend_url}`,
      `Quintet | 2027-01-31 (start time unknown) | TivoliVredenburg, Utrecht | EUR 13.5-27 | jazz, live, free | ${second!.frontend_url}`,
      "More events available: call again with offset=2.",
    ]);
  });

  test("rejects unknown query field with -32602", async () => {
    const outcome = await dispatchJsonRpc(
      toolCall(3, "localpulse.events.list", { query: "jazz" }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    expect((outcome.body as { error: { code: number } }).error.code).toBe(-32602);
  });
});

describe("tools/call — localpulse.events.get_detail", () => {
  test("null detail → -32004 event_not_found pointing at events.list", async () => {
    getEventDetailMock.mockImplementation(async () => null);
    const outcome = await dispatchJsonRpc(
      toolCall(4, "localpulse.events.get_detail", { poster_id: "poster-none-42" }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as unknown as {
      error: { code: number; message: string; data: { error_code: string } };
    };
    expect(body.error.code).toBe(-32004);
    expect(body.error.message).toContain("localpulse.events.list");
    expect(body.error.data.error_code).toBe("event_not_found");
  });
});

describe("tools/call — removed search tool", () => {
  test("localpulse.search.events returns -32601 Unknown tool", async () => {
    const outcome = await dispatchJsonRpc(
      toolCall(5, "localpulse.search.events", { query: "jazz" }),
    );
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    const body = outcome.body as { error: { code: number; message: string } };
    expect(body.error.code).toBe(-32601);
    expect(body.error.message).toBe("Unknown tool: localpulse.search.events");
  });
});
