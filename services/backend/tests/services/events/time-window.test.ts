/**
 * Time-window tests — matches the Python time_window rules.
 *
 * Verifies `today` and `weekend` windows across DST-respecting zones.
 * `upcoming` is handled at the repository layer (window_start=now,
 * window_end=null) so this test suite only pins the structured windows.
 */

import { describe, expect, test } from "bun:test";

import {
  computeTimeWindow,
  resolveTimezoneName,
} from "../../../src/services/events/time-window";

describe("resolveTimezoneName", () => {
  test("empty / undefined maps to UTC", () => {
    expect(resolveTimezoneName(undefined)).toBe("UTC");
    expect(resolveTimezoneName(null)).toBe("UTC");
    expect(resolveTimezoneName("")).toBe("UTC");
  });

  test("accepts IANA names", () => {
    expect(resolveTimezoneName("Europe/Amsterdam")).toBe("Europe/Amsterdam");
  });

  test("throws on unknown zones", () => {
    expect(() => resolveTimezoneName("Not/AZone")).toThrow();
  });
});

describe("computeTimeWindow — today", () => {
  test("UTC reference: today = [00:00, 24:00) UTC", () => {
    const now = new Date("2026-04-17T12:00:00Z");
    const window = computeTimeWindow("today", {
      timezone: "UTC",
      nowUtc: now,
    });
    expect(window.startUtc.toISOString()).toBe("2026-04-17T00:00:00.000Z");
    expect(window.endUtc.toISOString()).toBe("2026-04-18T00:00:00.000Z");
  });

  test("Amsterdam reference: local midnight is ~22:00 UTC in summer", () => {
    // 2026-07-15 14:00 UTC = 2026-07-15 16:00 CEST (UTC+2). Local midnight
    // that day → 2026-07-14 22:00 UTC. End → 2026-07-15 22:00 UTC.
    const now = new Date("2026-07-15T14:00:00Z");
    const window = computeTimeWindow("today", {
      timezone: "Europe/Amsterdam",
      nowUtc: now,
    });
    expect(window.startUtc.toISOString()).toBe("2026-07-14T22:00:00.000Z");
    expect(window.endUtc.toISOString()).toBe("2026-07-15T22:00:00.000Z");
  });
});

describe("computeTimeWindow — weekend", () => {
  test("Monday → upcoming Saturday 00:00 local", () => {
    // 2026-04-13 Monday 12:00 Amsterdam (CEST, UTC+2) → 10:00 UTC.
    const now = new Date("2026-04-13T10:00:00Z");
    const window = computeTimeWindow("weekend", {
      timezone: "Europe/Amsterdam",
      nowUtc: now,
    });
    // Saturday 2026-04-18 00:00 CEST = 2026-04-17 22:00 UTC.
    expect(window.startUtc.toISOString()).toBe("2026-04-17T22:00:00.000Z");
    // Monday 2026-04-20 00:00 CEST = 2026-04-19 22:00 UTC.
    expect(window.endUtc.toISOString()).toBe("2026-04-19T22:00:00.000Z");
  });

  test("Sunday uses the current weekend", () => {
    // 2026-04-19 Sunday 10:00 UTC (CEST = 12:00 local).
    const now = new Date("2026-04-19T10:00:00Z");
    const window = computeTimeWindow("weekend", {
      timezone: "Europe/Amsterdam",
      nowUtc: now,
    });
    // Current weekend = Saturday 2026-04-18 00:00 CEST.
    expect(window.startUtc.toISOString()).toBe("2026-04-17T22:00:00.000Z");
    expect(window.endUtc.toISOString()).toBe("2026-04-19T22:00:00.000Z");
  });

  test("Saturday uses today as the weekend start", () => {
    const now = new Date("2026-04-18T10:00:00Z"); // Saturday 12:00 CEST
    const window = computeTimeWindow("weekend", {
      timezone: "Europe/Amsterdam",
      nowUtc: now,
    });
    expect(window.startUtc.toISOString()).toBe("2026-04-17T22:00:00.000Z");
    expect(window.endUtc.toISOString()).toBe("2026-04-19T22:00:00.000Z");
  });
});
