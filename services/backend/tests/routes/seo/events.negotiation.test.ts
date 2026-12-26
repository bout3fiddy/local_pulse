/**
 * Content negotiation on the canonical event page route.
 *
 * Verifies that `Accept` header branches return the correct representation
 * with the right Content-Type, Vary, Link-alternate, and X-Robots-Tag
 * headers; that sibling `.md` / `.json` URLs bypass negotiation; and that
 * stale city slugs 308-redirect while preserving the requested suffix.
 */

import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import {
  afterAll,
  beforeAll,
  describe,
  expect,
  mock,
  test,
} from "bun:test";
import { Hono } from "hono";

import type { EventDetail } from "@localpulse/api-contracts";
import { EventPageDocumentSchema } from "@localpulse/api-contracts";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";

const SNAPSHOTS_DIR = resolve(
  dirname(fileURLToPath(import.meta.url)),
  "../../snapshots/seo",
);

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.APP_NAME = "Local Pulse";
  process.env.SITE_URL = "https://localpulse.nl";
  process.env.DEFAULT_TIMEZONE = "Europe/Amsterdam";
  process.env.FRONTEND_DIST_DIR = SNAPSHOTS_DIR;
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

function buildDetail(overrides: Partial<EventDetail> = {}): EventDetail {
  return {
    poster: {
      poster_id: "abcd1234",
      file_path: null,
      status: "compiled",
      ticketing_url: "https://example.com/tickets",
    },
    event: {
      event_id: "evt-1",
      title: "Summer Fest",
      description: "A night of music at Paradiso.",
      schedule: null,
      event_datetime: "2026-05-01T20:00:00+02:00",
      event_datetimes: null,
      event_datetime_ranges: [{ start: "2026-05-01T20:00:00+02:00" }],
      performers: ["Band A"],
      pricing: null,
      event_page_url: null,
      is_recurring: false,
      recurrence_pattern: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      start_time_unknown: false,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
      tags: ["jazz"],
      moods: [],
      embed_urls: [],
    },
    poster_url: "https://cdn.example/posters/abcd1234.jpg",
    poster_media: [
      {
        id: "m-1",
        poster_id: "abcd1234",
        media_type: "image",
        sort_order: 0,
        is_primary: true,
        width: 1200,
        height: 800,
        media_url: "https://cdn.example/posters/abcd1234.jpg",
        preview_url: null,
      },
    ],
    entities: [],
    venue_name: "Paradiso",
    venue_city: "Amsterdam",
    venue_maps_url: null,
    ...overrides,
  } as EventDetail;
}

const getEventBySlugMock = mock(async (_args: unknown) => null as unknown);
mock.module("../../../src/services/events/read-service", () => ({
  searchEvents: async () => [],
  getEventDetail: async () => null,
  getEventsBatch: async () => ({}),
  getEventBySlug: getEventBySlugMock,
  getEventSummary: async () => null,
}));

async function buildApp(): Promise<Hono<AppEnv>> {
  const { registerEventSeoRoutes } = await import("../../../src/routes/seo/events");
  const app = new Hono<AppEnv>();
  registerEventSeoRoutes(app);
  return app;
}

const CANONICAL_PATH = "/events/amsterdam/e/summer-fest--abcd1234";

describe("event page content negotiation", () => {
  test("default Accept serves HTML with Vary + Link alternates", async () => {
    getEventBySlugMock.mockImplementation(async () => buildDetail());
    const app = await buildApp();
    const res = await app.request(`${CANONICAL_PATH}`, {
      headers: { Accept: "text/html" },
    });
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("text/html");
    expect(res.headers.get("Vary")).toContain("Accept");
    const link = res.headers.get("Link") ?? "";
    expect(link).toContain(`<${CANONICAL_PATH}.md>`);
    expect(link).toContain(`rel="alternate"`);
    expect(link).toContain(`<${CANONICAL_PATH}.json>`);
    // Link `type` must match the canonical Content-Type constants so the
    // Content-Type on the wire, the offered-set in negotiation, and the
    // Link alternate `type` never drift apart.
    expect(link).toContain(`type="text/markdown; charset=utf-8; variant=GFM"`);
    expect(link).toContain(`type="application/json; charset=utf-8"`);
  });

  test("Accept: application/json returns EventPageDocument JSON", async () => {
    getEventBySlugMock.mockImplementation(async () => buildDetail());
    const app = await buildApp();
    const res = await app.request(`${CANONICAL_PATH}`, {
      headers: { Accept: "application/json" },
    });
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    expect(res.headers.get("Vary")).toContain("Accept");
    const body = await res.json();
    const parsed = EventPageDocumentSchema.safeParse(body);
    expect(parsed.success).toBe(true);
  });

  test("Accept: text/markdown returns GFM markdown", async () => {
    getEventBySlugMock.mockImplementation(async () => buildDetail());
    const app = await buildApp();
    const res = await app.request(`${CANONICAL_PATH}`, {
      headers: { Accept: "text/markdown" },
    });
    expect(res.status).toBe(200);
    const ct = res.headers.get("Content-Type") ?? "";
    expect(ct).toContain("text/markdown");
    expect(ct).toContain("variant=GFM");
    expect(res.headers.get("Vary")).toContain("Accept");
    const body = await res.text();
    expect(body).toContain("# Summer Fest");
    expect(body).toContain("Paradiso");
  });

  test(".json sibling URL bypasses negotiation and returns JSON", async () => {
    getEventBySlugMock.mockImplementation(async () => buildDetail());
    const app = await buildApp();
    const res = await app.request(`${CANONICAL_PATH}.json`);
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    const body = await res.json();
    expect(EventPageDocumentSchema.safeParse(body).success).toBe(true);
  });

  test(".md sibling URL bypasses negotiation and returns markdown", async () => {
    getEventBySlugMock.mockImplementation(async () => buildDetail());
    const app = await buildApp();
    const res = await app.request(`${CANONICAL_PATH}.md`);
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("text/markdown");
    const body = await res.text();
    expect(body).toContain("# Summer Fest");
  });

  test("stale city slug on .md 308s to canonical .md", async () => {
    getEventBySlugMock.mockImplementation(async () => buildDetail());
    const app = await buildApp();
    const res = await app.request(
      "/events/zoetermeer/e/summer-fest--abcd1234.md",
    );
    expect(res.status).toBe(308);
    expect(res.headers.get("Location")).toBe(`${CANONICAL_PATH}.md`);
  });

  test("no-city URL 308s to canonical city URL (HTML)", async () => {
    getEventBySlugMock.mockImplementation(async () => buildDetail());
    const app = await buildApp();
    const res = await app.request("/events/e/summer-fest--abcd1234");
    expect(res.status).toBe(308);
    expect(res.headers.get("Location")).toBe(CANONICAL_PATH);
  });

  test("Accept: application/xml falls back to HTML (no 406)", async () => {
    getEventBySlugMock.mockImplementation(async () => buildDetail());
    const app = await buildApp();
    const res = await app.request(CANONICAL_PATH, {
      headers: { Accept: "application/xml" },
    });
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("text/html");
  });

  test("expired event adds X-Robots-Tag on JSON branch", async () => {
    getEventBySlugMock.mockImplementation(async () =>
      buildDetail({
        event: {
          ...buildDetail().event,
          event_datetime: "2020-01-01T20:00:00+02:00",
        } as EventDetail["event"],
      }),
    );
    const app = await buildApp();
    const res = await app.request(`${CANONICAL_PATH}.json`);
    expect(res.status).toBe(200);
    expect(res.headers.get("X-Robots-Tag")).toContain("noindex");
  });

  test("missing event returns 404 with representation-appropriate body", async () => {
    getEventBySlugMock.mockImplementation(async () => null);
    const app = await buildApp();

    const jsonRes = await app.request(`${CANONICAL_PATH}.json`);
    expect(jsonRes.status).toBe(404);
    expect(jsonRes.headers.get("Content-Type")).toContain("application/json");
    const jsonBody = await jsonRes.json();
    expect(jsonBody).toHaveProperty("error");

    const mdRes = await app.request(`${CANONICAL_PATH}.md`);
    expect(mdRes.status).toBe(404);
    expect(mdRes.headers.get("Content-Type")).toContain("text/markdown");
  });

  test("negotiated 404 sets Vary: Accept so CDNs don't cross-serve variants", async () => {
    getEventBySlugMock.mockImplementation(async () => null);
    const app = await buildApp();

    // Negotiated 404s (canonical URL, no suffix) — Accept decides the body.
    for (const accept of [
      "text/html",
      "application/json",
      "text/markdown",
    ]) {
      const res = await app.request(CANONICAL_PATH, {
        headers: { Accept: accept },
      });
      expect(res.status).toBe(404);
      expect(res.headers.get("Vary") ?? "").toContain("Accept");
    }

    // Sibling .json / .md 404s also set Vary: Accept — same URL on the
    // negotiation path (canonical redirect) must stay cache-safe.
    const jsonRes = await app.request(`${CANONICAL_PATH}.json`);
    expect(jsonRes.status).toBe(404);
    expect(jsonRes.headers.get("Vary") ?? "").toContain("Accept");

    const mdRes = await app.request(`${CANONICAL_PATH}.md`);
    expect(mdRes.status).toBe(404);
    expect(mdRes.headers.get("Vary") ?? "").toContain("Accept");
  });

  test("HTML 404 returns the styled SPA shell with noindex, status 404, and Vary: Accept", async () => {
    getEventBySlugMock.mockImplementation(async () => null);
    const app = await buildApp();

    const res = await app.request(CANONICAL_PATH, {
      headers: { Accept: "text/html" },
    });
    expect(res.status).toBe(404);
    expect(res.headers.get("Content-Type")).toContain("text/html");
    expect(res.headers.get("Vary") ?? "").toContain("Accept");

    const html = await res.text();
    expect(html).toContain('<div id="root"></div>');
    expect(html).toContain('<meta name="robots" content="noindex">');
    expect(html).not.toContain('content="Baseline"');
    expect(html).not.toContain('"@type":"WebSite"');
  });

  test("HTML 404 falls back to plain HTML when built frontend dist is missing", async () => {
    const prevDistDir = process.env.FRONTEND_DIST_DIR;
    process.env.FRONTEND_DIST_DIR = "/nonexistent-frontend-dist-dir";
    resetSettingsForTesting();

    try {
      getEventBySlugMock.mockImplementation(async () => null);
      const app = await buildApp();

      const res = await app.request(CANONICAL_PATH, {
        headers: { Accept: "text/html" },
      });
      expect(res.status).toBe(404);
      expect(res.headers.get("Content-Type")).toContain("text/html");
      expect(res.headers.get("Vary") ?? "").toContain("Accept");

      const html = await res.text();
      expect(html).toContain("<h1>404 - Event Not Found</h1>");
    } finally {
      process.env.FRONTEND_DIST_DIR = prevDistDir;
      resetSettingsForTesting();
    }
  });
});
