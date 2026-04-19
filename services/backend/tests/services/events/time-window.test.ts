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

describe("computeTimeWindow — DST transitions", () => {
  // Regression (Codex P2): endUtc was computed via +24h / +48h from
  // startUtc, so the local window was always 24h / 48h of wall-clock
  // time even on DST days. In Europe/Amsterdam the March spring-forward
  // makes the local "day" 23h, and the October fall-back makes it 25h.
  // After the fix, endUtc is derived by converting the next local
  // midnight via `zonedLocalToUtc`, so it correctly straddles the DST
  // flip.
  test("today across spring-forward: local day shrinks to 23h", () => {
    // 2026-03-29 is the European spring-forward date.
    // 2026-03-29 12:00 CEST = 2026-03-29 10:00 UTC.
    // Local midnight 03-29 CET (UTC+1) = 2026-03-28 23:00 UTC.
    // Next local midnight 03-30 CEST (UTC+2) = 2026-03-29 22:00 UTC.
    // So the today window is 23h, not 24h.
    const now = new Date("2026-03-29T10:00:00Z");
    const window = computeTimeWindow("today", {
      timezone: "Europe/Amsterdam",
      nowUtc: now,
    });
    expect(window.startUtc.toISOString()).toBe("2026-03-28T23:00:00.000Z");
    expect(window.endUtc.toISOString()).toBe("2026-03-29T22:00:00.000Z");
    const durationHours =
      (window.endUtc.getTime() - window.startUtc.getTime()) / 3_600_000;
    expect(durationHours).toBe(23);
  });

  test("today across fall-back: local day grows to 25h", () => {
    // 2026-10-25 is the European fall-back date.
    // Local midnight 10-25 CEST (UTC+2) = 2026-10-24 22:00 UTC.
    // Next local midnight 10-26 CET (UTC+1) = 2026-10-25 23:00 UTC.
    const now = new Date("2026-10-25T12:00:00Z");
    const window = computeTimeWindow("today", {
      timezone: "Europe/Amsterdam",
      nowUtc: now,
    });
    expect(window.startUtc.toISOString()).toBe("2026-10-24T22:00:00.000Z");
    expect(window.endUtc.toISOString()).toBe("2026-10-25T23:00:00.000Z");
    const durationHours =
      (window.endUtc.getTime() - window.startUtc.getTime()) / 3_600_000;
    expect(durationHours).toBe(25);
  });

  test("weekend covering fall-back Sunday is 49h of wall-clock time", () => {
    // Saturday 2026-10-24, Sunday 2026-10-25 (fall-back).
    // Sat 00:00 CEST (UTC+2) = 2026-10-23 22:00 UTC.
    // Mon 00:00 CET (UTC+1) = 2026-10-25 23:00 UTC.
    const now = new Date("2026-10-24T10:00:00Z"); // Saturday 12:00 CEST
    const window = computeTimeWindow("weekend", {
      timezone: "Europe/Amsterdam",
      nowUtc: now,
    });
    expect(window.startUtc.toISOString()).toBe("2026-10-23T22:00:00.000Z");
    expect(window.endUtc.toISOString()).toBe("2026-10-25T23:00:00.000Z");
    const durationHours =
      (window.endUtc.getTime() - window.startUtc.getTime()) / 3_600_000;
    expect(durationHours).toBe(49);
  });
});
