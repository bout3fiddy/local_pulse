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

// Mock the pool so `getPool()` doesn't explode when there's no DATABASE_URL.
mock.module("../../src/db/pool", () => ({
  getPool: () => ({}),
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

// Mock the read-service surface.
const searchEventsMock = mock(async (_args: unknown) => [] as unknown[]);
const searchPastEventsMock = mock(async (_args: unknown) => [] as unknown[]);
const getEventDetailMock = mock(async (_args: unknown) => null as unknown);
const getEventBySlugMock = mock(async (_args: unknown) => null as unknown);
const getEventsBatchMock = mock(
  async (_args: unknown) => ({}) as Record<string, unknown>,
);
const getCityCountsMock = mock(async (_args: unknown) => [] as unknown[]);

mock.module("../../src/services/events/read-service", () => ({
  searchEvents: searchEventsMock,
  searchPastEvents: searchPastEventsMock,
  getEventDetail: getEventDetailMock,
  getEventBySlug: getEventBySlugMock,
  getEventsBatch: getEventsBatchMock,
  getCityCounts: getCityCountsMock,
}));

// Match the house-style `beforeEach(clear)` used across other route tests
// (venues, users, auth-device …) so call counts don't leak across tests —
// this also lets individual cases assert `not.toHaveBeenCalled()` cleanly.
beforeEach(() => {
  searchEventsMock.mockClear();
  searchPastEventsMock.mockClear();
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

  // Regression: `parseInt("10abc") = 10`, so the original parser silently
  // accepted malformed pagination. The strict query schema now rejects
  // them at the Zod layer with 422 so cheap LLM callers see a corrective
  // error instead of a confidently-wrong unfiltered 200 built on
  // defaulted values.
  test("rejects non-integer limit with 422", async () => {
    const app = buildApp();
    const res = await app.request("/api/events?limit=10abc");
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: string;
      validation_issues: Array<{ loc: (string | number)[]; msg: string }>;
    };
    expect(typeof body.detail).toBe("string");
    expect(body.validation_issues[0].loc[0]).toBe("query");
  });

  // Regression (WP-06): `offset` was removed from the contract and the
  // handler; requests with `offset` must be 422'd by the strict query
  // validator rather than silently drop-and-200. This pins DRIFT #1 as
  // resolved.
  test("rejects `offset` with 422 (cursor-only pagination)", async () => {
    const app = buildApp();
    const res = await app.request("/api/events?offset=10");
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: string;
      validation_issues: Array<{ loc: (string | number)[]; msg: string; type: string }>;
      hint?: string;
    };
    // Zod's `unrecognized_keys` issue has an empty path; the validator
    // prepends the `query` source marker. The accompanying `msg` / `hint`
    // carry the rejected key name.
    expect(body.validation_issues[0].type).toBe("value_error.extra");
    expect(body.validation_issues[0].msg.toLowerCase()).toContain("offset");
    expect(body.hint).toContain("Supported keys");
    expect(body.hint).not.toContain("offset");
    expect(searchEventsMock).not.toHaveBeenCalled();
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

  // Regression: two separate Haiku cheap-agent smoke runs on prod
  // invented query params (`?from=…&to=…`, `?location=…&start_date=…`)
  // and the handler returned 200 with unfiltered results. Agents then
  // confidently reported the call had worked. Strict query validation
  // plus a machine-readable `hint` steers the agent back to the
  // documented keys or the MCP search tool instead.
  test("rejects unknown query keys with 422 + hint", async () => {
    const app = buildApp();
    const res = await app.request("/api/events?bogus=1");
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: string;
      validation_issues: Array<{ loc: (string | number)[]; msg: string; type: string }>;
      hint?: string;
    };
    expect(typeof body.detail).toBe("string");
    expect(body.validation_issues[0].type).toBe("value_error.extra");
    expect(body.validation_issues[0].loc[0]).toBe("query");
    expect(body.hint).toContain("Supported keys");
    expect(body.hint).toContain("localpulse.search.events");
    expect(searchEventsMock).not.toHaveBeenCalled();
  });

  // Regression: the strict validator must not 422 on keys advertised by
  // the `/.well-known/localpulse/index.json` manifest (cursor pagination)
  // or by `EventsQuerySchema` in `@localpulse/api-contracts`
  // (`query`, `time_intent`, `timezone`, `cursor`).
  test("accepts documented contract keys (query/time_intent/timezone)", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request(
      "/api/events?query=jazz&time_intent=weekend&timezone=Europe/Amsterdam",
    );
    expect(res.status).toBe(200);
    // `query`/`time_intent`/`timezone` are plumbed through to searchEvents
    // so the GET endpoint honors the search-flavour contract keys.
    expect(captured!.query).toBe("jazz");
    expect(captured!.time_intent).toBe("weekend");
    expect(captured!.timezone).toBe("Europe/Amsterdam");
  });

  test("rejects malformed cursor with 422 (wire shape)", async () => {
    const app = buildApp();
    const res = await app.request("/api/events?cursor=not*base64url!");
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: string;
      validation_issues: Array<{ loc: (string | number)[]; msg: string }>;
    };
    expect(typeof body.detail).toBe("string");
    expect(body.validation_issues[0].loc).toContain("cursor");
  });

  // Regression (Bugbot/Codex P1): cursor was validated at the schema
  // boundary but never read from `q` or forwarded to `searchEvents`,
  // so every page-2+ request silently returned page 1. The decoded
  // cursor is now a numeric offset that drives a slice over the
  // hybrid-search + filter result set.
  test("advances the page when cursor decodes to a non-zero offset", async () => {
    const all = Array.from({ length: 40 }, (_, i) => ({ poster_id: `p${i}` }));
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      const wide = all.slice(0, (args as { limit: number }).limit);
      return wide;
    });
    const app = buildApp();
    // `cursor=encode(10)` — base64url of the ASCII string "10".
    const cursor = Buffer.from("10", "utf-8").toString("base64url");
    const res = await app.request(`/api/events?limit=5&cursor=${cursor}`);
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      events: Array<{ poster_id: string }>;
      count: number;
      has_more: boolean;
      next_cursor: string | null;
    };
    // The handler must have requested offset + limit + 1 = 16 rows
    // so it can slice [10, 15) and peek one row past the window.
    expect(captured!.limit).toBe(16);
    expect(body.events.map((e) => e.poster_id)).toEqual([
      "p10",
      "p11",
      "p12",
      "p13",
      "p14",
    ]);
    expect(body.has_more).toBe(true);
    expect(body.next_cursor).toBe(
      Buffer.from("15", "utf-8").toString("base64url"),
    );
  });

  // Regression: a cursor payload that passes the base64url wire check
  // but decodes to garbage (e.g. "abc") must 422 rather than silently
  // starting from offset 0 and masking a client bug.
  test("rejects cursor that decodes to a non-integer with 422", async () => {
    const bogus = Buffer.from("abc", "utf-8").toString("base64url");
    const app = buildApp();
    const res = await app.request(`/api/events?cursor=${bogus}`);
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: string;
      validation_issues: Array<{ loc: (string | number)[]; type: string }>;
    };
    expect(body.validation_issues[0].loc).toContain("cursor");
    expect(body.validation_issues[0].type).toBe("value_error.cursor");
    expect(searchEventsMock).not.toHaveBeenCalled();
  });

  test("returns next_cursor=null when the slice exhausts the result set", async () => {
    searchEventsMock.mockImplementation(async () =>
      Array.from({ length: 2 }, (_, i) => ({ poster_id: `p${i}` })),
    );
    const app = buildApp();
    const res = await app.request("/api/events?limit=5");
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      events: unknown[];
      has_more: boolean;
      next_cursor: string | null;
    };
    expect(body.events).toHaveLength(2);
    expect(body.has_more).toBe(false);
    expect(body.next_cursor).toBeNull();
  });

  // Regression (Codex P1 + follow-up P2): `next_cursor` must not
  // round-trip to a 422, AND `has_more` must track cursor
  // availability — not raw row count. A response that claims
  // `has_more: true` with `next_cursor: null` leaves the client
  // unable to advance; pin both signals together.
  test("reports has_more=false and next_cursor=null past the depth ceiling", async () => {
    searchEventsMock.mockImplementation(async (args: unknown) => {
      const { limit } = args as { limit: number };
      return Array.from({ length: limit }, (_, i) => ({ poster_id: `p${i}` }));
    });
    const app = buildApp();
    const cursor = Buffer.from("480", "utf-8").toString("base64url");
    const res = await app.request(`/api/events?limit=25&cursor=${cursor}`);
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      has_more: boolean;
      next_cursor: string | null;
    };
    // 480 + 25 = 505 > 500. No cursor can be emitted, so has_more
    // must report false too — otherwise callers loop or surface a
    // "load more" affordance that can't actually advance.
    expect(body.next_cursor).toBeNull();
    expect(body.has_more).toBe(false);
  });

  // Regression: the strict schema accepted any `timezone` string, so
  // passing `Not/A_Zone` together with `time_intent` would reach
  // `searchEvents` → `resolveTimezoneName` → 500. The superRefine now
  // rejects invalid IANA zones at the 422 layer.
  test("rejects invalid timezone with 422 before reaching the service", async () => {
    const app = buildApp();
    const res = await app.request(
      "/api/events?time_intent=weekend&timezone=Not/A_Zone",
    );
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: string;
      validation_issues: Array<{ loc: (string | number)[]; msg: string }>;
    };
    expect(typeof body.detail).toBe("string");
    expect(body.validation_issues[0].loc).toContain("timezone");
    expect(searchEventsMock).not.toHaveBeenCalled();
  });

  test("accepts a valid IANA timezone together with time_intent", async () => {
    searchEventsMock.mockImplementation(async () => []);
    const app = buildApp();
    const res = await app.request(
      "/api/events?time_intent=weekend&timezone=Europe/Amsterdam",
    );
    expect(res.status).toBe(200);
  });

  // Regression: `?query=a` used to reach `searchEvents` and trigger the
  // hybrid search path (embedding work) even though POST
  // /api/events/search rejects / coerces any query below
  // SEARCH_QUERY_MIN_LENGTH. GET now mirrors that normalization — short
  // queries drop to undefined and the endpoint lists events instead.
  test("drops sub-min-length query before calling searchEvents", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request("/api/events?query=a");
    expect(res.status).toBe(200);
    expect(captured!.query).toBeUndefined();
  });

  test("forwards query at or above min length to searchEvents", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request("/api/events?query=ja");
    expect(res.status).toBe(200);
    expect(captured!.query).toBe("ja");
  });

  test("forwards city param to searchEvents", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request("/api/events?city=utrecht");
    expect(res.status).toBe(200);
    expect(captured).not.toBeNull();
    expect(captured!.city).toBe("utrecht");
  });

  // The handler does not lowercase `city` — that happens inside
  // `searchEvents` via `normalizeFilterValue`. Document the handler
  // boundary so future refactors don't accidentally move that
  // responsibility.
  test("passes mixed-case city through as-is", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request("/api/events?city=Utrecht");
    expect(res.status).toBe(200);
    expect(captured!.city).toBe("Utrecht");
  });

  test("rejects empty city with 422", async () => {
    const app = buildApp();
    const res = await app.request("/api/events?city=");
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: string;
      validation_issues: Array<{ loc: (string | number)[]; msg: string }>;
    };
    expect(typeof body.detail).toBe("string");
    expect(body.validation_issues[0].loc).toContain("city");
  });

  // Positive combined regression: strict validation must not break the
  // legitimate `limit + window_start` call pattern the frontend uses.
  test("accepts limit + naive window_start together under strict validation", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request(
      "/api/events?limit=5&window_start=2026-04-26T00:00:00",
    );
    expect(res.status).toBe(200);
    // fetchLimit = limit + 1 for pagination peek.
    expect(captured!.limit).toBe(6);
    const ts = captured!.window_start as Date;
    expect(ts.toISOString()).toBe("2026-04-26T00:00:00.000Z");
  });

  // Regression: the original handler defaulted to `?limit=50` and
  // capped at `SEARCH_LIMIT_MAX = 100`, producing the chip-vs-grid
  // mismatch that motivated this refactor (chip says "Amsterdam 66"
  // but only ~30 cards land on screen). With no `?limit=`, the route
  // now returns every matching row in one response (up to the hard
  // ceiling) and emits no cursor — the caller can paginate explicitly
  // when they want.
  test("returns all matching rows and no cursor when ?limit= is omitted", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return Array.from({ length: 137 }, (_, i) => ({ poster_id: `p${i}` }));
    });
    const app = buildApp();
    const res = await app.request("/api/events");
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      events: unknown[];
      count: number;
      has_more: boolean;
      next_cursor: string | null;
    };
    expect(body.events).toHaveLength(137);
    expect(body.count).toBe(137);
    expect(body.has_more).toBe(false);
    expect(body.next_cursor).toBeNull();
    // Pagination peek (`offset + limit + 1`) doesn't apply here — the
    // service is asked to return up to the hard ceiling in one go and
    // sliced locally. `offset` MUST NOT be forwarded: the read-service
    // applies SQL OFFSET on filter / list paths, so passing it here
    // would double-skip rows when the local slicer reapplies it
    // (Codex-flagged P1).
    expect(captured!.offset).toBeUndefined();
    expect(captured!.limit).toBeGreaterThanOrEqual(137);
  });

  // Regression (Corridor security): without a server-side ceiling on
  // `?limit=` and the no-limit path, a public caller could ask for
  // `?limit=999999999` (or hammer the no-limit path) and force an
  // unbounded fetch. `?limit=` is clamped to `CURSOR_MAX_OFFSET` so
  // cursor pagination always works, and the no-limit path is bounded
  // by `LIST_LIMIT_HARD_MAX` separately.
  test("clamps oversized ?limit= to the cursor depth ceiling", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request("/api/events?limit=999999999");
    expect(res.status).toBe(200);
    // fetchLimit = offset 0 + clamped(limit) + 1 = 501 at the hard
    // ceiling; a billion-row request can never reach the read-service.
    expect(captured!.limit).toBe(501);
  });

  // Regression (Codex P2): when `?limit=` exceeded `CURSOR_MAX_OFFSET`,
  // `nextOffset` could overshoot the depth ceiling and the handler
  // emitted `has_more: false` / `next_cursor: null` even with more
  // rows queued — silently truncating the result set. Clamping
  // `?limit=` to the depth ceiling keeps cursor advancement honest.
  test("emits next_cursor when limit equals the cursor depth ceiling and more rows exist", async () => {
    searchEventsMock.mockImplementation(async (args: unknown) => {
      const { limit } = args as { limit: number };
      return Array.from({ length: limit }, (_, i) => ({ poster_id: `p${i}` }));
    });
    const app = buildApp();
    // 1000 is silently clamped to CURSOR_MAX_OFFSET (500).
    const res = await app.request("/api/events?limit=1000");
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      events: unknown[];
      has_more: boolean;
      next_cursor: string | null;
    };
    // 500 in the page + a 501st-row peek means more data exists,
    // and the second page's offset is exactly at the ceiling — so
    // the cursor MUST be emitted.
    expect(body.events).toHaveLength(500);
    expect(body.has_more).toBe(true);
    expect(body.next_cursor).not.toBeNull();
  });

  // Regression (Codex P1, double cursor offset): `buildListResponse`
  // used to pass `offset` into the read-service AND slice the result
  // again with the same `offset`. On filter / past paths that apply
  // SQL OFFSET, the second slice double-skipped rows so cursor pages
  // could go empty while data still existed. The handler must hand the
  // caller a window that starts at row `offset` of the matching set —
  // never row `2 * offset`.
  test("does not double-apply cursor offset to the read-service", async () => {
    const all = Array.from({ length: 40 }, (_, i) => ({ poster_id: `p${i}` }));
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      // Simulate the SQL-OFFSET behaviour the read-service applies on
      // filter / list paths: the rows it returns already start at
      // `args.offset`. If the route forwards `offset` AND slices again
      // locally, the response page is shifted twice (p20–p24 instead
      // of p10–p14).
      const argRecord = args as { limit: number; offset?: number };
      const offset = argRecord.offset ?? 0;
      return all.slice(offset, offset + argRecord.limit);
    });
    const app = buildApp();
    const cursor = Buffer.from("10", "utf-8").toString("base64url");
    const res = await app.request(`/api/events?limit=5&cursor=${cursor}`);
    expect(res.status).toBe(200);
    const body = (await res.json()) as { events: Array<{ poster_id: string }> };
    expect(body.events.map((e) => e.poster_id)).toEqual([
      "p10",
      "p11",
      "p12",
      "p13",
      "p14",
    ]);
    // Pinning the contract: the route must NOT forward `offset` to
    // the read-service. Local slicing is the single source of truth.
    expect(captured!.offset).toBeUndefined();
  });

  // Regression: an explicit `?limit=` above the legacy `SEARCH_LIMIT_MAX`
  // (100) used to be silently clamped down. Now the route honours the
  // requested page size verbatim up to the hard ceiling. Cursor
  // pagination still works for callers that opt in.
  test("does not clamp explicit ?limit= below the legacy ceiling", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request("/api/events?limit=500");
    expect(res.status).toBe(200);
    // fetchLimit = offset 0 + limit 500 + 1 = 501.
    expect(captured!.limit).toBe(501);
  });
});

describe("GET /api/events/past", () => {
  test("returns past-only rows from searchPastEvents", async () => {
    searchPastEventsMock.mockImplementation(async () => [
      { poster_id: "old-1" },
      { poster_id: "old-2" },
    ]);
    const app = buildApp();
    const res = await app.request("/api/events/past");
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      events: Array<{ poster_id: string }>;
      count: number;
      has_more: boolean;
      next_cursor: string | null;
    };
    expect(body.events.map((e) => e.poster_id)).toEqual(["old-1", "old-2"]);
    expect(body.count).toBe(2);
    expect(body.has_more).toBe(false);
    expect(body.next_cursor).toBeNull();
    // Past route must not accidentally call the upcoming wrapper.
    expect(searchEventsMock).not.toHaveBeenCalled();
    expect(searchPastEventsMock).toHaveBeenCalled();
  });

  test("forwards city filter to the past wrapper", async () => {
    let captured: Record<string, unknown> | null = null;
    searchPastEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request("/api/events/past?city=amsterdam");
    expect(res.status).toBe(200);
    expect(captured!.city).toBe("amsterdam");
  });

  test("paginates with cursor + limit like /api/events", async () => {
    const all = Array.from({ length: 30 }, (_, i) => ({ poster_id: `p${i}` }));
    searchPastEventsMock.mockImplementation(async (args: unknown) => {
      const wide = all.slice(0, (args as { limit: number }).limit);
      return wide;
    });
    const app = buildApp();
    const cursor = Buffer.from("5", "utf-8").toString("base64url");
    const res = await app.request(`/api/events/past?limit=5&cursor=${cursor}`);
    expect(res.status).toBe(200);
    const body = (await res.json()) as {
      events: Array<{ poster_id: string }>;
      has_more: boolean;
      next_cursor: string | null;
    };
    expect(body.events.map((e) => e.poster_id)).toEqual([
      "p5",
      "p6",
      "p7",
      "p8",
      "p9",
    ]);
    expect(body.has_more).toBe(true);
    expect(body.next_cursor).toBe(
      Buffer.from("10", "utf-8").toString("base64url"),
    );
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
      detail: string;
      validation_issues: Array<{ loc: string[]; msg: string }>;
    };
    expect(typeof body.detail).toBe("string");
    expect(body.validation_issues[0].loc[0]).toBe("body");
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

  // Regression (WP-06): the public REST surface must accept `upcoming` as
  // a first-class intent — the landing page widened its `SearchTimeIntent`
  // to the full public set in the same WP and frontend callers now pass it
  // through. MCP continues to narrow (`today | weekend`) — see
  // `libs/api-contracts/src/search/intents.test.ts`.
  test("accepts time_intent=upcoming on POST /api/events/search", async () => {
    let captured: Record<string, unknown> | null = null;
    searchEventsMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return [];
    });
    const app = buildApp();
    const res = await app.request("/api/events/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: "jazz", time_intent: "upcoming" }),
    });
    expect(res.status).toBe(200);
    expect(captured!.time_intent).toBe("upcoming");
  });

  // Regression (WP-06 + Codex P1): batch cap aligned contract ↔ route at
  // 100, AND the service layer now honors the full ≤100 window (the
  // prior `slice(0, 10)` inside getEventsBatch silently truncated so
  // ids 11..100 returned no detail). Assert the route forwards the
  // full id list.
  test("forwards up to 100 poster_ids through to getEventsBatch", async () => {
    let captured: Record<string, unknown> | null = null;
    getEventsBatchMock.mockImplementation(async (args: unknown) => {
      captured = args as Record<string, unknown>;
      return {};
    });
    const app = buildApp();
    const ids = Array.from({ length: 100 }, (_, i) => `p-${i}`);
    const res = await app.request("/api/events/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ poster_ids: ids }),
    });
    expect(res.status).toBe(200);
    expect(Array.isArray(captured!.poster_ids)).toBe(true);
    expect((captured!.poster_ids as string[]).length).toBe(100);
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
    expect(body.detail).toContain("Event not found");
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

describe("GET /api/events/city-counts", () => {
  test("returns server-computed city counts in a stable envelope", async () => {
    getCityCountsMock.mockImplementation(async () => [
      { city: "Amsterdam", slug: "amsterdam", count: 58 },
      { city: "Utrecht", slug: "utrecht", count: 62 },
    ]);
    const app = buildApp();
    const res = await app.request("/api/events/city-counts");
    expect(res.status).toBe(200);
    const body = (await res.json()) as { cities: unknown[] };
    expect(Array.isArray(body.cities)).toBe(true);
    expect(body.cities).toEqual([
      { city: "Amsterdam", slug: "amsterdam", count: 58 },
      { city: "Utrecht", slug: "utrecht", count: 62 },
    ]);
  });

  // Regression: Hono's static prefix routing must win against the
  // generic `/api/events/:poster_id` route mounted after it. Without
  // this ordering the request would have been parsed as a poster_id
  // lookup with the literal string "city-counts".
  test("is matched before the generic /api/events/:poster_id route", async () => {
    getCityCountsMock.mockImplementation(async () => []);
    getEventDetailMock.mockImplementation(async () => null);
    const app = buildApp();
    const res = await app.request("/api/events/city-counts");
    expect(res.status).toBe(200);
    expect(getCityCountsMock).toHaveBeenCalledTimes(1);
    expect(getEventDetailMock).not.toHaveBeenCalled();
  });
});
