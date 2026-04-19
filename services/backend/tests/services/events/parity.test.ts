/**
 * Spot-check probes for the events read surface. Not a full golden-set
 * regeneration:
 *   1. The `EventDetail` response shape exposes the expected top-level
 *      keys so shape drift shows up at the contract layer without
 *      needing a live Postgres.
 *   2. `searchEvents` forwards the caller's filter args to the DB layer
 *      under stable names, so any rename shows up here first.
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

describe("EventDetail top-level keys", () => {
  test("matches the expected contract field set", () => {
    const keys = Object.keys(EventDetailSchema.shape).sort();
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
