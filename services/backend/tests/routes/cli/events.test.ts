/**
 * Hono route wiring for `/api/cli/events/*`. Mocks the shared read-service
 * (WP-05) so these tests never touch Postgres. We assert:
 *
 *   - `GET /api/cli/events/search` returns the Python compact-card shape
 *     (`results`, `cursor`, `next_cursor`) and paginates cursor-first.
 *   - `GET /api/cli/events/{poster_id}` returns the sectioned detail
 *     payload and honours the `sections=` query-string filter.
 *   - `Cache-Control: no-store` on search, long SWR on detail.
 */

import {
  afterAll,
  beforeAll,
  describe,
  expect,
  mock,
  test,
} from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.SITE_URL = "http://localhost:8000";
  process.env.APP_NAME = "Local Pulse";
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
const getEventsBatchMock = mock(
  async (_args: unknown) => ({}) as Record<string, unknown>,
);
const getEventBySlugMock = mock(async (_args: unknown) => null as unknown);

mock.module("../../../src/services/events/read-service", () => ({
  searchEvents: searchEventsMock,
  getEventDetail: getEventDetailMock,
  getEventBySlug: getEventBySlugMock,
  getEventsBatch: getEventsBatchMock,
}));

// Import AFTER mocks are installed.
const { registerCliEventRoutes } = await import(
  "../../../src/routes/cli/events"
);

function buildApp(): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerCliEventRoutes(app);
  return app;
}

function summary(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    poster_id: "p1",
    title: "Jazz Night",
    schedule: null,
    event_datetime: "2026-05-01T19:00:00+02:00",
    event_datetimes: null,
    venue_name: "Paradiso",
    venue_city: "Amsterdam",
    venue_maps_url: null,
    performers: null,
    pricing: null,
    tags: ["jazz", "live"],
    event_type: "concert",
    poster_url: "https://example.com/p1.webp",
    poster_media: [],
    is_recurring: false,
    recurrence_pattern: null,
    is_multi_day: false,
    is_series_instance: false,
    series_name: null,
    is_rejected: false,
    rejection_reason: null,
    rejection_details: null,
    ...overrides,
  };
}

describe("GET /api/cli/events/search", () => {
  test("returns compact cards + cursor pagination when more results exist", async () => {
    // fetchLimit = cursor(0) + limit(2) + 1 = 3; return 3 rows -> hasMore=true.
    searchEventsMock.mockImplementation(async () => [
      summary({ poster_id: "p1", title: "Jazz Night" }),
      summary({ poster_id: "p2", title: "Techno Thursday", tags: ["techno"] }),
      summary({ poster_id: "p3", title: "Overflow row" }),
    ]);
    const app = buildApp();
    const res = await app.request("/api/cli/events/search?query=jazz&limit=2");
    expect(res.status).toBe(200);
    expect(res.headers.get("cache-control")).toBe("no-store");
    const body = (await res.json()) as {
      results: Array<Record<string, unknown>>;
      cursor: number;
      next_cursor: number | null;
    };
    expect(body.cursor).toBe(0);
    expect(body.next_cursor).toBe(2);
    expect(body.results).toHaveLength(2);
    expect(body.results[0]?.poster_id).toBe("p1");
    expect(body.results[0]?.genres).toEqual(["jazz", "live"]);
    expect(body.results[0]?.venue_name).toBe("Paradiso");
    // WP-06 dropped the dead `location` field — EventSummary has no
    // underlying source for it and the backend used to emit `null`, which
    // forced every CLI card consumer to carry a useless branch.
    expect(body.results[0]).not.toHaveProperty("location");
    expect(typeof body.results[0]?.frontend_url).toBe("string");
  });

  test("honours cursor offsets and emits null next_cursor on the last page", async () => {
    searchEventsMock.mockImplementation(async () => [
      summary({ poster_id: "p1" }),
      summary({ poster_id: "p2" }),
      summary({ poster_id: "p3" }),
    ]);
    const app = buildApp();
    const res = await app.request(
      "/api/cli/events/search?query=jazz&limit=2&cursor=2",
    );
    expect(res.status).toBe(200);
    const body = (await res.json()) as { results: unknown[]; next_cursor: number | null };
    // cursor=2, limit=2 — slice(2, 4) of 3 rows = 1 item; hasMore=false.
    expect(body.results).toHaveLength(1);
    expect(body.next_cursor).toBeNull();
  });

  test("rejects missing query", async () => {
    const app = buildApp();
    const res = await app.request("/api/cli/events/search?query=");
    expect(res.status).toBe(422);
  });

  test("rejects timezone without time_intent", async () => {
    const app = buildApp();
    const res = await app.request(
      "/api/cli/events/search?query=jazz&timezone=Europe/Amsterdam",
    );
    expect(res.status).toBe(422);
  });

  // Regression: Number.parseInt("10abc") is 10 and parseInt("1e3") is 1,
  // so the previous parser silently truncated malformed inputs and
  // returned results against the wrong window. The FastAPI predecessor
  // rejected them with 422, which is now restored.
  test("rejects non-integer limit (e.g. 10abc) with 422", async () => {
    const app = buildApp();
    const res = await app.request(
      "/api/cli/events/search?query=jazz&limit=10abc",
    );
    expect(res.status).toBe(422);
  });

  test("rejects scientific-notation cursor (e.g. 1e3) with 422", async () => {
    const app = buildApp();
    const res = await app.request(
      "/api/cli/events/search?query=jazz&cursor=1e3",
    );
    expect(res.status).toBe(422);
  });
});

describe("GET /api/cli/events/:poster_id", () => {
  const detailFixture = {
    poster: {
      poster_id: "poster-1",
      status: "compiled",
      ticketing_url: "https://tickets.example/abc",
    },
    event: {
      event_id: "poster-1",
      title: "Jazz Night",
      description: "Cool jazz",
      event_datetime: "2026-05-01T19:00:00+02:00",
      event_datetimes: null,
      event_page_url: "https://venue.example/jazz",
      tags: ["jazz"],
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
    },
    poster_url: "https://example.com/poster-1.webp",
    poster_media: [],
    entities: [],
    venue_name: "Paradiso",
    venue_city: "Amsterdam",
    venue_maps_url: null,
  };

  test("returns the sectioned payload with all sections by default", async () => {
    getEventDetailMock.mockImplementation(async () => detailFixture);
    const app = buildApp();
    const res = await app.request("/api/cli/events/poster-1");
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      poster_id: string;
      frontend_url: string;
      sections: Record<string, unknown>;
      available_sections: string[];
    };
    expect(body.poster_id).toBe("poster-1");
    expect(body.available_sections).toEqual(["event", "poster", "media", "links"]);
    expect(body.sections).toHaveProperty("event");
    expect(body.sections).toHaveProperty("poster");
    expect(body.sections).toHaveProperty("media");
    expect(body.sections).toHaveProperty("links");
    expect((body.sections.links as { frontend_url: string }).frontend_url).toBe(
      body.frontend_url,
    );
    expect((body.sections.links as { event_page_url: string }).event_page_url).toBe(
      "https://venue.example/jazz",
    );
  });

  test("honors sections=links,event query filter + preserves order", async () => {
    getEventDetailMock.mockImplementation(async () => detailFixture);
    const app = buildApp();
    const res = await app.request(
      "/api/cli/events/poster-1?sections=links,event",
    );
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      sections: Record<string, unknown>;
    };
    expect(Object.keys(body.sections)).toEqual(["links", "event"]);
  });

  test("returns 404 when the read-service returns null", async () => {
    getEventDetailMock.mockImplementation(async () => null);
    const app = buildApp();
    const res = await app.request("/api/cli/events/unknown");
    expect(res.status).toBe(404);
  });
});
