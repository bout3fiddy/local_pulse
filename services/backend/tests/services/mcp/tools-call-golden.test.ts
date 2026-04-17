/**
 * Per-tool happy-path goldens for `tools/call`.
 *
 * Each golden pairs a JSON-RPC request with the expected envelope
 * response. The read-service layer is mocked so the tools deterministically
 * return the canonical fixture values — the test pins the wire-level
 * shape (field set, ordering, tool text) that external agents depend on.
 *
 * Port parity: these structured payloads mirror Python's
 * `src/local_pulse/mcp/services/tool_handlers_events.py` field-for-field.
 */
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

// Fixture rows returned by the mocked read-service. Field names match
// Python's `EventSummary` serializer + `EventDetail` composite.
const SEARCH_SUMMARIES = [
  {
    poster_id: "11111111-1111-4111-8111-111111111111",
    title: "Jazz at Paradiso",
    schedule: null,
    event_datetime: "2026-06-12T20:00:00+02:00",
    event_datetimes: null,
    venue_name: "Paradiso",
    venue_city: "Amsterdam",
    venue_maps_url: null,
    performers: null,
    pricing: null,
    tags: ["jazz"],
    event_type: null,
    poster_url: "https://cdn.localpulse.nl/posters/first.jpg",
    poster_media: [],
    is_recurring: false,
    recurrence_pattern: null,
    is_multi_day: false,
    is_series_instance: false,
    series_name: null,
    is_rejected: false,
    rejection_reason: null,
    rejection_details: null,
  },
  {
    poster_id: "22222222-2222-4222-8222-222222222222",
    title: "Smooth Jazz Night",
    schedule: null,
    event_datetime: "2026-06-15T19:30:00+02:00",
    event_datetimes: null,
    venue_name: "Bimhuis",
    venue_city: "Amsterdam",
    venue_maps_url: null,
    performers: null,
    pricing: null,
    tags: [],
    event_type: null,
    poster_url: "https://cdn.localpulse.nl/posters/second.jpg",
    poster_media: [],
    is_recurring: false,
    recurrence_pattern: null,
    is_multi_day: false,
    is_series_instance: false,
    series_name: null,
    is_rejected: false,
    rejection_reason: null,
    rejection_details: null,
  },
];

const EVENT_DETAIL_FIXTURE = {
  event: {
    title: "Jazz at Paradiso",
    event_datetime: "2026-06-12T20:00:00+02:00",
    event_page_url: null,
  },
  poster: {
    poster_id: "11111111-1111-4111-8111-111111111111",
    status: "published",
  },
  poster_url: "https://cdn.localpulse.nl/posters/abc.jpg",
  poster_media: [],
  venue_name: "Paradiso",
  venue_city: "Amsterdam",
};

mock.module("../../../src/services/events/read-service", () => ({
  searchEvents: async () => SEARCH_SUMMARIES,
  getEventDetail: async () => EVENT_DETAIL_FIXTURE,
  getEventSummary: async () => null,
  getEventBySlug: async () => null,
  getEventsBatch: async () => ({}),
}));

// Import after mocks so the dispatcher binds the stubbed read-service.
const { dispatchJsonRpc } = await import(
  "../../../src/services/mcp/dispatcher"
);

const GOLDEN_DIR = join(import.meta.dir, "..", "..", "golden", "mcp");

interface GoldenFile {
  request: Record<string, unknown>;
  outcome: {
    kind: "response" | "notification";
    status: number;
    body?: Record<string, unknown>;
  };
}

function loadGolden(name: string): GoldenFile {
  const raw = readFileSync(join(GOLDEN_DIR, name), "utf8");
  return JSON.parse(raw) as GoldenFile;
}

describe("tools/call happy-path goldens", () => {
  for (const name of [
    "search-events.json",
    "event-summary.json",
    "event-detail.json",
  ]) {
    test(`matches ${name}`, async () => {
      const golden = loadGolden(name);
      const outcome = await dispatchJsonRpc(JSON.stringify(golden.request));
      expect(outcome.kind).toBe("response");
      if (outcome.kind !== "response") return;
      expect(outcome.status).toBe(golden.outcome.status);
      expect(outcome.body as unknown).toEqual(
        (golden.outcome.body ?? {}) as unknown,
      );
    });
  }
});
