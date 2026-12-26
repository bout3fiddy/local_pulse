import { afterAll, beforeAll, describe, expect, mock, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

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

const EVENT_DETAIL_FIXTURE = {
  event: {
    event_id: "11111111-1111-4111-8111-111111111111",
    title: "Jazz at Paradiso",
    description: "A Tuesday-night trio session in the main hall.",
    schedule: null,
    event_datetime: "2026-06-12T20:00:00+02:00",
    event_datetimes: null,
    event_datetime_ranges: [
      { start: "2026-06-12T20:00:00+02:00", stop: "2026-06-12T23:30:00+02:00" },
    ],
    performers: null,
    pricing: { free: false, amount: 18, currency: "EUR" },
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
    tags: ["jazz", "live"],
    lineup_text: null,
    embed_urls: [
      { url: "https://artistx.bandcamp.com/album/one", platform: "bandcamp" },
    ],
  },
  poster: {
    poster_id: "11111111-1111-4111-8111-111111111111",
    file_path: null,
    status: "published",
    tags: ["jazz", "live"],
    user_provided_urls: null,
    ticketing_url: "https://shop.example.com/jazz-paradiso",
    enriched_at: null,
  },
  poster_url: "https://cdn.localpulse.nl/posters/abc.jpg",
  poster_media: [],
  entities: [
    {
      entity_id: 42,
      name: "Artist X",
      entity_type: "performer",
      description: null,
      event_role: "headliner",
      links: null,
    },
  ],
  venue_name: "Paradiso",
  venue_city: "Amsterdam",
  venue_maps_url: null,
};

mock.module("../../../src/services/events/read-service", () => ({
  listEvents: async () => [],
  getCatalog: async () => ({ total_events: 0, total_cities: 0, mcp_url: "https://localpulse.nl/mcp", cities: [] }),
  getEventDetail: async () => EVENT_DETAIL_FIXTURE,
  listPastEvents: async () => [],
  getEventBySlug: async () => null,
  getEventsBatch: async () => ({}),
  getCityCounts: async () => [],
  getCityCatalogFeed: async () => null,
}));

const { dispatchJsonRpc } = await import(
  "../../../src/services/mcp/dispatcher"
);

const GOLDEN_DIR = join(import.meta.dir, "..", "..", "golden", "mcp");

describe("tools/call happy-path goldens", () => {
  test("matches event-detail.json", async () => {
    const golden = JSON.parse(
      readFileSync(join(GOLDEN_DIR, "event-detail.json"), "utf8"),
    ) as {
      request: Record<string, unknown>;
      outcome: { kind: "response"; status: number; body?: Record<string, unknown> };
    };
    const outcome = await dispatchJsonRpc(JSON.stringify(golden.request));
    expect(outcome.kind).toBe("response");
    if (outcome.kind !== "response") return;
    expect(outcome.status).toBe(golden.outcome.status);
    expect(outcome.body as unknown).toEqual(golden.outcome.body);
  });
});
