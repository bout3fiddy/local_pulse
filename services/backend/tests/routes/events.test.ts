import {
  afterAll,
  beforeAll,
  beforeEach,
  describe,
  expect,
  mock,
  test,
} from "bun:test";
import { Hono } from "hono";

import { resetSettingsForTesting } from "../../src/config/env";
import { registerEventRoutes } from "../../src/routes/events";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

mock.module("../../src/db/pool", () => ({
  getPool: () => ({}),
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

const listEventsMock = mock(async (_args: unknown) => [] as unknown[]);
const listPastEventsMock = mock(async (_args: unknown) => [] as unknown[]);
const getEventDetailMock = mock(async (_args: unknown) => null as unknown);
const getEventBySlugMock = mock(async (_args: unknown) => null as unknown);
const getEventsBatchMock = mock(
  async (_args: unknown) => ({}) as Record<string, unknown>,
);
const getCityCountsMock = mock(async (_args: unknown) => [] as unknown[]);

mock.module("../../src/services/events/read-service", () => ({
  listEvents: listEventsMock,
  listPastEvents: listPastEventsMock,
  getEventDetail: getEventDetailMock,
  getEventBySlug: getEventBySlugMock,
  getEventsBatch: getEventsBatchMock,
  getCityCounts: getCityCountsMock,
  getCatalog: async () => ({ total_events: 0, total_cities: 0, mcp_url: "", cities: [] }),
  getCityCatalogFeed: async () => null,
}));

beforeEach(() => {
  listEventsMock.mockClear();
  listPastEventsMock.mockClear();
  getEventDetailMock.mockClear();
  getEventBySlugMock.mockClear();
  getEventsBatchMock.mockClear();
  getCityCountsMock.mockClear();
});

function buildApp(): Hono<never> {
  const app = new Hono<never>();
  registerEventRoutes(app as unknown as Parameters<typeof registerEventRoutes>[0]);
  return app;
}

describe("GET /api/events", () => {
  test("defaults limit=50, offset=0 and returns SQL offset pagination envelope", async () => {
    listEventsMock.mockImplementation(async () =>
      Array.from({ length: 51 }, (_, i) => ({ poster_id: `p${i}` })),
    );
    const app = buildApp();
    const res = await app.request("/api/events");
    expect(res.status).toBe(200);
    expect(res.headers.get("Cache-Control")).toContain("public, max-age=60");
    const body = (await res.json()) as {
      events: unknown[];
      count: number;
      has_more: boolean;
      offset: number;
      limit: number;
      next_offset: number | null;
    };
    expect(body.events).toHaveLength(50);
    expect(body.count).toBe(50);
    expect(body.has_more).toBe(true);
    expect(body.offset).toBe(0);
    expect(body.limit).toBe(50);
    expect(body.next_offset).toBe(50);
  });

  test("forwards city, kind, free, date_from, date_to, limit (up to 1000), and unbounded offset", async () => {
    listEventsMock.mockImplementation(async () => [{ poster_id: "p1" }]);
    const app = buildApp();
    const res = await app.request(
      "/api/events?city=amsterdam&kind=concert&free=true&date_from=2026-05-01&date_to=2026-05-31&limit=1000&offset=1500",
    );
    expect(res.status).toBe(200);
    const arg = listEventsMock.mock.calls[0]![0] as {
      city: string;
      event_type: string;
      free: boolean;
      limit: number;
      offset: number;
      window_start: Date;
      window_end: Date;
    };
    expect(arg.city).toBe("amsterdam");
    expect(arg.event_type).toBe("concert");
    expect(arg.free).toBe(true);
    expect(arg.limit).toBe(1001);
    expect(arg.offset).toBe(1500);
    expect(arg.window_start.toISOString()).toBe("2026-05-01T00:00:00.000Z");
    expect(arg.window_end.toISOString()).toBe("2026-06-01T00:00:00.000Z");
  });

  test("rejects ?query= (search removed) and ?limit=1001 with 422", async () => {
    const app = buildApp();
    expect((await app.request("/api/events?query=jazz")).status).toBe(422);
    expect((await app.request("/api/events?limit=1001")).status).toBe(422);
    expect((await app.request("/api/events?limit=10abc")).status).toBe(422);
    expect((await app.request("/api/events?date_from=2026-02-30")).status).toBe(422);
  });

  test("POST /api/events/search is removed (404)", async () => {
    const app = buildApp();
    const res = await app.request("/api/events/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: "jazz" }),
    });
    expect(res.status).toBe(404);
  });
});

describe("GET /api/events/past, /city-counts, /batch, /:poster_id, /by-slug/:slug", () => {
  test("GET /api/events/past returns paginated past events", async () => {
    listPastEventsMock.mockImplementation(async () => [{ poster_id: "past-1" }]);
    const app = buildApp();
    const res = await app.request("/api/events/past?city=utrecht&limit=10&offset=20");
    expect(res.status).toBe(200);
    const body = (await res.json()) as { events: unknown[]; offset: number; limit: number };
    expect(body.events).toHaveLength(1);
    expect(body.offset).toBe(20);
    expect(body.limit).toBe(10);
  });

  test("GET /api/events/city-counts returns cities", async () => {
    getCityCountsMock.mockImplementation(async () => [
      { city: "Amsterdam", slug: "amsterdam", count: 42 },
    ]);
    const app = buildApp();
    const res = await app.request("/api/events/city-counts");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({
      cities: [{ city: "Amsterdam", slug: "amsterdam", count: 42 }],
    });
  });

  test("POST /api/events/batch returns detail map", async () => {
    getEventsBatchMock.mockImplementation(async () => ({ p1: { poster_id: "p1" } }));
    const app = buildApp();
    const res = await app.request("/api/events/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ poster_ids: ["p1"] }),
    });
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ p1: { poster_id: "p1" } });
  });

  test("GET /api/events/:poster_id returns 404 event_not_found when missing", async () => {
    getEventDetailMock.mockImplementation(async () => null);
    const app = buildApp();
    const res = await app.request("/api/events/missing-id");
    expect(res.status).toBe(404);
    const body = (await res.json()) as { code: string };
    expect(body.code).toBe("event_not_found");
  });

  test("GET /api/events/by-slug/:slug returns detail when found", async () => {
    getEventBySlugMock.mockImplementation(async () => ({ poster: { poster_id: "p1" } }));
    const app = buildApp();
    const res = await app.request("/api/events/by-slug/my-event?city_slug=amsterdam");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ poster: { poster_id: "p1" } });
  });
});
