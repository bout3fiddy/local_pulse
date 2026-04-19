/**
 * Hono route wiring for the events surface.
 *
 * These tests mock the read-service (so we don't need Postgres) and
 * focus on request/response shape:
 *   - list endpoint returns `{events, count, has_more}`.
 *   - search validation: empty query without filters → 422.
 *   - batch endpoint returns a poster_id → detail map.
 *   - detail endpoint returns 404 when the service returns null.
 *
 * We bind the routes onto a fresh Hono instance to avoid pulling in the
 * full createApp middleware stack.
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

// Mock the pool so `getPool()` doesn't explode when there's no DATABASE_URL.
mock.module("../../src/db/pool", () => ({
  getPool: () => ({}),
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

// Mock the read-service surface.
const searchEventsMock = mock(async (_args: unknown) => [] as unknown[]);
const getEventDetailMock = mock(async (_args: unknown) => null as unknown);
const getEventBySlugMock = mock(async (_args: unknown) => null as unknown);
const getEventsBatchMock = mock(
  async (_args: unknown) => ({}) as Record<string, unknown>,
);

mock.module("../../src/services/events/read-service", () => ({
  searchEvents: searchEventsMock,
  getEventDetail: getEventDetailMock,
  getEventBySlug: getEventBySlugMock,
  getEventsBatch: getEventsBatchMock,
}));

function buildApp(): Hono<never> {
  const app = new Hono<never>();
  registerEventRoutes(app as unknown as Parameters<typeof registerEventRoutes>[0]);
  return app;
}

describe("GET /api/events", () => {
  test("returns the first `limit` results and sets has_more when overflowed", async () => {
    searchEventsMock.mockImplementation(async () =>
      Array.from({ length: 4 }, (_, i) => ({ poster_id: `p${i}` })),
    );
    const app = buildApp();
    const res = await app.request("/api/events?limit=3");
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      events: unknown[];
      count: number;
      has_more: boolean;
    };
    expect(body.events).toHaveLength(3);
    expect(body.count).toBe(3);
    expect(body.has_more).toBe(true);
  });

  // Regression: parseInt("10abc") = 10 and parseInt("1e3") = 1, so the
  // previous parser silently accepted malformed pagination values.
  // clampListLimit / clampOffset must reject non-integer tokens and fall
  // back to defaults instead of producing confusing windows.
  test("falls back to default limit when raw limit is not a strict integer", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request("/api/events?limit=10abc&offset=1e3");
    expect(res.status).toBe(200);
    expect(captured).not.toBeNull();
    // clampListLimit default is 50; fetchLimit = limit+1 = 51.
    expect(captured!.limit).toBe(51);
    // clampOffset default is 0; "1e3" is not strict-integer.
    expect(captured!.offset).toBe(0);
  });

  // Regression: `new Date("2026-02-30")` does not throw; it normalizes to
  // March 2, silently shifting the filter window. parseWindowStart now
  // rejects impossible calendar dates.
  test("ignores invalid calendar dates in window_start", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request("/api/events?window_start=2026-02-30");
    expect(res.status).toBe(200);
    expect(captured).not.toBeNull();
    // Invalid dates must not reach the read-service as a shifted Date.
    expect(captured!.window_start).toBeUndefined();
  });

  // Regression (Codex follow-up): time-field overflow must also be
  // rejected — `2026-02-28T24:00:00Z` normalizes to March 1 and
  // `...T12:60:00Z` to the next hour. Previous fix only round-tripped
  // year/month/day, letting time overflow leak through.
  test("ignores time-overflow forms in window_start (24:00, :60)", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    for (const badTs of [
      "2026-02-28T24:00:00Z",
      "2026-05-01T12:60:00Z",
      "2026-05-01T12:00:60Z",
    ]) {
      captured = null;
      const res = await app.request(
        `/api/events?window_start=${encodeURIComponent(badTs)}`,
      );
      expect(res.status).toBe(200);
      expect(captured!.window_start).toBeUndefined();
    }
  });

  test("also rejects impossible datetime forms like 2026-02-30T12:00:00Z", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request(
      "/api/events?window_start=2026-02-30T12:00:00Z",
    );
    expect(res.status).toBe(200);
    expect(captured!.window_start).toBeUndefined();
  });

  // Regression (Codex follow-up): impossible calendar dates must also
  // be rejected for non-UTC offsets. Prior fix only round-tripped when
  // the timezone was `Z`/`+00:00`, so `2026-02-30T12:00:00+02:00`
  // slipped through and was normalized to March 2 before reaching the
  // read-service. Calendar validity is TZ-agnostic — the check now
  // always runs.
  test("rejects impossible calendar dates for non-UTC offsets", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    for (const badTs of [
      "2026-02-30T12:00:00+02:00",
      "2025-04-31T12:00:00-05:00",
      "2026-02-29T00:00:00+0100", // 2026 is not a leap year
    ]) {
      captured = null;
      const res = await app.request(
        `/api/events?window_start=${encodeURIComponent(badTs)}`,
      );
      expect(res.status).toBe(200);
      expect(captured!.window_start).toBeUndefined();
    }
  });

  test("accepts a valid ISO window_start", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request(
      "/api/events?window_start=2026-05-01T19:00:00Z",
    );
    expect(res.status).toBe(200);
    expect(captured).not.toBeNull();
    expect(captured!.window_start).toBeInstanceOf(Date);
  });

  // Regression (Codex P2): naive datetimes without a TZ suffix must be
  // interpreted as UTC, not the server's local timezone. Otherwise the
  // same query returns different result sets depending on where the
  // backend process runs.
  test("treats naive window_start as UTC (independent of process TZ)", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request(
      "/api/events?window_start=2026-05-01T12:00:00",
    );
    expect(res.status).toBe(200);
    const ts = captured!.window_start as Date;
    // Must equal the UTC instant regardless of server TZ.
    expect(ts.toISOString()).toBe("2026-05-01T12:00:00.000Z");
  });
});

describe("POST /api/events/search", () => {
  test("422 when neither query nor filters provided", async () => {
    const app = buildApp();
    const res = await app.request("/api/events/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: Array<{ loc: string[]; msg: string }>;
    };
    expect(body.detail[0].loc[0]).toBe("body");
  });

  test("accepts a query and returns events envelope", async () => {
    searchEventsMock.mockImplementation(async () => [{ poster_id: "p1" }]);
    const app = buildApp();
    const res = await app.request("/api/events/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: "jazz", limit: 5 }),
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as { events: unknown[]; has_more: boolean };
    expect(body.events).toHaveLength(1);
    expect(body.has_more).toBe(false);
  });
});

describe("POST /api/events/batch", () => {
  test("delegates to getEventsBatch and returns its result", async () => {
    getEventsBatchMock.mockImplementation(async () => ({
      "poster-1": { poster: { poster_id: "poster-1" } },
    }));
    const app = buildApp();
    const res = await app.request("/api/events/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ poster_ids: ["poster-1"] }),
    });
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body["poster-1"]).toBeDefined();
  });
});

describe("GET /api/events/:poster_id", () => {
  test("404 when detail is null", async () => {
    getEventDetailMock.mockImplementation(async () => null);
    const app = buildApp();
    const res = await app.request("/api/events/not-a-poster");
    expect(res.status).toBe(404);
    const body = (await res.json()) as { detail: string };
    expect(body.detail).toBe("Event not found");
  });

  test("200 when detail is present", async () => {
    getEventDetailMock.mockImplementation(async () => ({
      poster: { poster_id: "p1" },
    }));
    const app = buildApp();
    const res = await app.request("/api/events/p1");
    expect(res.status).toBe(200);
  });

  // Python parity: non-UUID input is NOT pre-validated. The raw string
  // is forwarded to the DB and a null detail becomes a 404.
  test("404 for non-UUID id when detail resolves to null (Python parity)", async () => {
    let captured: Record<string, unknown> | null = null;
    getEventDetailMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return null;
    });
    const app = buildApp();
    const res = await app.request("/api/events/not-a-uuid");
    expect(res.status).toBe(404);
    expect(captured).not.toBeNull();
    expect(captured!.poster_id).toBe("not-a-uuid");
  });
});

describe("GET /api/events/by-slug/:slug", () => {
  test("404 when slug does not resolve", async () => {
    getEventBySlugMock.mockImplementation(async () => null);
    const app = buildApp();
    const res = await app.request("/api/events/by-slug/some-event-12345678");
    expect(res.status).toBe(404);
  });

  test("forwards city_slug query param", async () => {
    let captured: Record<string, unknown> | null = null;
    getEventBySlugMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return { poster: { poster_id: "p1" } };
    });
    const app = buildApp();
    const res = await app.request(
      "/api/events/by-slug/some-event-12345678?city_slug=amsterdam",
    );
    expect(res.status).toBe(200);
    expect(captured).not.toBeNull();
    expect(captured!.city_slug).toBe("amsterdam");
    expect(captured!.event_slug).toBe("some-event-12345678");
  });
});
