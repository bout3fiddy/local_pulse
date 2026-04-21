/**
 * Tests for `DateRangeSchema` — the strict writer date range consumed by
 * every event-draft-data writer path (CLI publish/draft-create, backend
 * draft autosave, backend publish).
 *
 * The schema binds `start` and `stop` to `DateTimeAmsterdam` (ISO-8601
 * with an explicit `±HH:MM` offset — `Z` and naive strings rejected), so
 * host-timezone differences cannot produce a validate-in-one-env-fail-in-
 * another regression: every accepted value parses to the same UTC
 * instant regardless of the host clock.
 */

import { describe, expect, it } from "bun:test";

import { DateRangeSchema } from "../src/drafts/event-draft-data";

describe("DateRangeSchema — strict writer datetime", () => {
  it("accepts offset-bearing start/stop and validates stop > start", () => {
    const res = DateRangeSchema.safeParse({
      start: "2026-05-01T10:00:00+02:00",
      stop: "2026-05-01T13:00:00+02:00",
    });
    expect(res.success).toBe(true);
  });

  it("rejects stop < start under true UTC comparison", () => {
    // Start 12:00 UTC-equivalent, stop 11:00 UTC-equivalent → reject.
    const res = DateRangeSchema.safeParse({
      start: "2026-05-01T12:00:00+00:00",
      stop: "2026-05-01T13:00:00+02:00",
    });
    expect(res.success).toBe(false);
  });

  it("rejects Z-suffixed start (no zone info)", () => {
    const res = DateRangeSchema.safeParse({
      start: "2026-05-01T10:00:00Z",
    });
    expect(res.success).toBe(false);
  });

  it("rejects naive start (no offset)", () => {
    const res = DateRangeSchema.safeParse({
      start: "2026-05-01T10:00:00",
    });
    expect(res.success).toBe(false);
  });

  it("rejects Z-suffixed stop even when start is valid", () => {
    const res = DateRangeSchema.safeParse({
      start: "2026-05-01T10:00:00+02:00",
      stop: "2026-05-01T13:00:00Z",
    });
    expect(res.success).toBe(false);
  });

  it("accepts a stop of null (open-ended range)", () => {
    const res = DateRangeSchema.safeParse({
      start: "2026-05-01T10:00:00+02:00",
      stop: null,
    });
    expect(res.success).toBe(true);
  });
});
