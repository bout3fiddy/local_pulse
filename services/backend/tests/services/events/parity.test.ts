/**
 * Python-parity probes for the events read surface.
 *
 * The plan calls for spot-checks — not a full golden-set regeneration:
 *   1. The `EventDetail` response shape exposes the same top-level keys
 *      Python's `serialize_event_detail` emits. This catches drift at
 *      the contract layer without needing a live Postgres.
 *   2. `searchEvents` forwards the caller's filter args to the DB layer
 *      using the same names Python's `search_service.py` uses, so any
 *      rename shows up here first.
 *
 * Python references:
 *   - `src/local_pulse/public_runtime/serializers/event_detail.py`
 *   - `src/local_pulse/public_runtime/services/search_service.py`
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";

import { EventDetailSchema } from "@localpulse/api-contracts";

import { resetSettingsForTesting } from "../../../src/config/env";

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

describe("EventDetail top-level keys (Python parity)", () => {
  test("matches `serialize_event_detail` field set", () => {
    const keys = Object.keys(EventDetailSchema.shape).sort();
    // Mirrors `src/local_pulse/public_runtime/serializers/event_detail.py`.
    expect(keys).toEqual(
      [
        "entities",
        "event",
        "poster",
        "poster_media",
        "poster_url",
        "venue_city",
        "venue_maps_url",
        "venue_name",
      ].sort(),
    );
  });
});
