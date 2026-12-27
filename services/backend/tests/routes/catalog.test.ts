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

import type { AppEnv } from "../../src/app/createApp";
import { resetSettingsForTesting } from "../../src/config/env";
import {
  buildCityIcsFeed,
  registerCatalogRoutes,
} from "../../src/routes/catalog";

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

mock.module("../../src/db/pool", () => ({
  getPool: () => ({}),
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

const getCatalogMock = mock(async () => ({
  total_events: 15,
  total_cities: 1,
  mcp_url: "https://localpulse.nl/mcp",
  cities: [
    {
      city: "Amsterdam",
      slug: "amsterdam",
      country: "Netherlands",
      venue_count: 6,
      today_count: 2,
      tomorrow_count: 3,
      next_week_count: 10,
      upcoming_count: 15,
      json_url: "/amsterdam.json",
      ics_url: "/amsterdam.ics",
    },
  ],
}));

const getCityCatalogFeedMock = mock(async (args: { citySlug: string }) => {
  if (args.citySlug !== "amsterdam") return null;
  return {
    city: "Amsterdam",
    slug: "amsterdam",
    country: "Netherlands",
    venue_count: 6,
    total_upcoming: 1,
    json_url: "/amsterdam.json",
    ics_url: "/amsterdam.ics",
    events: [
      {
        poster_id: "11111111-1111-4111-8111-111111111111",
        title: "Jazz, Live; Night",
        schedule: null,
        event_datetime: "2026-06-12T20:00:00+02:00",
        start_time_unknown: false,
        event_datetimes: null,
        venue_name: "Paradiso",
        venue_city: "Amsterdam",
        venue_maps_url: null,
        performers: null,
        pricing: null,
        tags: ["jazz"],
        event_type: "concert",
        poster_url: "https://images.localpulse.nl/a.jpg",
        poster_media: [],
        embed_urls: [],
        ticketing_url: null,
        is_recurring: false,
        recurrence_pattern: null,
        is_multi_day: false,
        is_series_instance: false,
        series_name: null,
        is_rejected: false,
        rejection_reason: null,
        rejection_details: null,
      },
    ],
  };
});

mock.module("../../src/services/events/read-service", () => ({
  getCatalog: getCatalogMock,
  getCityCatalogFeed: getCityCatalogFeedMock,
  listEvents: async () => [],
  listPastEvents: async () => [],
  getEventDetail: async () => null,
  getEventBySlug: async () => null,
  getEventsBatch: async () => ({}),
  getCityCounts: async () => [],
}));

beforeEach(() => {
  getCatalogMock.mockClear();
  getCityCatalogFeedMock.mockClear();
});

function buildApp(): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerCatalogRoutes(app);
  app.get("*", (c) => c.text("SPA_FALLBACK"));
  return app;
}

describe("Catalog feed routes", () => {
  test("GET /catalog.json returns city index with cache headers", async () => {
    const app = buildApp();
    const res = await app.request("/catalog.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    expect(res.headers.get("Cache-Control")).toBe(
      "public, max-age=60, stale-while-revalidate=300",
    );
    const body = (await res.json()) as { total_events: number; mcp_url: string; cities: unknown[] };
    expect(body.total_events).toBe(15);
    expect(body.mcp_url).toBe("https://localpulse.nl/mcp");
    expect(body.cities).toHaveLength(1);
  });

  test("GET /:city.json returns full upcoming feed and 404 for unknown city", async () => {
    const app = buildApp();
    const ok = await app.request("/amsterdam.json");
    expect(ok.status).toBe(200);
    expect(ok.headers.get("Cache-Control")).toBe(
      "public, max-age=60, stale-while-revalidate=300",
    );
    const body = (await ok.json()) as { slug: string; total_upcoming: number; events: unknown[] };
    expect(body.slug).toBe("amsterdam");
    expect(body.total_upcoming).toBe(1);
    expect(body.events).toHaveLength(1);

    const missing = await app.request("/atlantis.json");
    expect(missing.status).toBe(404);
    expect(((await missing.json()) as { code: string }).code).toBe("city_not_found");
  });

  test("GET /:city.json?view=list keeps only the fields the city page shows", async () => {
    const app = buildApp();
    const res = await app.request("/amsterdam.json?view=list");
    expect(res.status).toBe(200);
    const body = (await res.json()) as { events: Record<string, unknown>[] };
    expect(Object.keys(body.events[0]!).sort()).toEqual([
      "event_datetime",
      "event_datetimes",
      "event_type",
      "poster_id",
      "poster_url",
      "pricing",
      "start_time_unknown",
      "tags",
      "title",
      "venue_city",
      "venue_name",
    ]);
  });

  test("GET /:city.ics returns valid RFC 5545 calendar feed", async () => {
    const app = buildApp();
    const res = await app.request("/amsterdam.ics");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toBe("text/calendar; charset=utf-8");
    const text = await res.text();
    expect(text).toContain("BEGIN:VCALENDAR\r\n");
    expect(text).toContain("BEGIN:VEVENT\r\n");
    expect(text).toContain("UID:11111111-1111-4111-8111-111111111111@localpulse.nl\r\n");
    expect(text).toContain("DTSTART:20260612T180000Z\r\n");
    expect(text).toContain("DTEND:20260612T200000Z\r\n");
    expect(text).toContain("SUMMARY:Jazz\\, Live\\; Night\r\n");
    expect(text).toContain("LOCATION:Paradiso\\, Amsterdam\r\n");
    expect(text).toContain("URL:https://localpulse.nl/events/amsterdam/");
    expect(text).toContain("END:VCALENDAR\r\n");
  });

  test("non-feed top-level routes (/about, /dev, /amsterdam) fall through to SPA", async () => {
    const app = buildApp();
    for (const path of ["/about", "/dev", "/amsterdam"]) {
      const res = await app.request(path);
      expect(res.status).toBe(200);
      expect(await res.text()).toBe("SPA_FALLBACK");
    }
  });

  test("buildCityIcsFeed exports every upcoming date and keeps the main date's UID", async () => {
    const feed = (await getCityCatalogFeedMock({ citySlug: "amsterdam" }))!;
    const id = feed.events[0]!.poster_id;
    const repeating = {
      ...feed,
      events: [
        {
          ...feed.events[0]!,
          event_datetime: "2026-06-05T18:00:00Z",
          event_datetimes: [
            "2026-06-05T18:00:00Z",
            "2026-06-12T18:00:00Z",
            "2026-06-19T18:00:00Z",
          ],
        },
      ],
    } as unknown as Parameters<typeof buildCityIcsFeed>[0];
    const starts = (now: string) =>
      buildCityIcsFeed(repeating, "https://localpulse.nl", new Date(now))
        .split("\r\n")
        .filter((line) => /^(UID|DTSTART)/.test(line));

    expect(starts("2026-06-10T12:00:00Z")).toEqual([
      `UID:${id}-20260612T180000Z@localpulse.nl`,
      "DTSTART:20260612T180000Z",
      `UID:${id}-20260619T180000Z@localpulse.nl`,
      "DTSTART:20260619T180000Z",
    ]);
    expect(starts("2026-06-05T20:00:00Z")).toContain(`UID:${id}@localpulse.nl`);
    expect(starts("2026-07-01T12:00:00Z")).toEqual([
      `UID:${id}@localpulse.nl`,
      "DTSTART:20260605T180000Z",
    ]);
  });

  test("buildCityIcsFeed skips undated events cleanly", () => {
    const ics = buildCityIcsFeed(
      {
        city: "Utrecht",
        slug: "utrecht",
        country: "Netherlands",
        venue_count: 1,
        total_upcoming: 0,
        json_url: "/utrecht.json",
        ics_url: "/utrecht.ics",
        events: [],
      },
      "https://localpulse.nl",
      new Date("2026-05-01T12:00:00Z"),
    );
    expect(ics).toContain("BEGIN:VCALENDAR");
    expect(ics).not.toContain("BEGIN:VEVENT");
  });

  test("an event without a known start time is an all-day calendar entry", async () => {
    const feed = (await getCityCatalogFeedMock({ citySlug: "amsterdam" }))!;
    const event = {
      ...feed.events[0]!,
      event_datetime: "2027-07-03",
      event_datetimes: ["2027-07-03"],
      start_time_unknown: true,
    };
    const ics = buildCityIcsFeed(
      { ...feed, events: [event] } as unknown as Parameters<typeof buildCityIcsFeed>[0],
      "https://localpulse.nl",
      new Date("2027-07-01T00:00:00Z"),
    );
    expect(ics).toContain("DTSTART;VALUE=DATE:20270703\r\n");
    expect(ics).toContain("DTEND;VALUE=DATE:20270704\r\n");
    expect(ics).not.toContain("DTSTART:");
  });
});
