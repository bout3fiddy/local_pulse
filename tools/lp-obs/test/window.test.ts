import { describe, expect, test } from "bun:test";

import { parseDuration, resolveWindow } from "../src/core/window";

describe("window resolution", () => {
  test("parses duration shorthand", () => {
    expect(parseDuration("5h")).toEqual({ raw: "5h", count: 5, unit: "h" });
    expect(parseDuration("7d")).toEqual({ raw: "7d", count: 7, unit: "d" });
  });

  test("derives last 5 complete hours plus previous comparison", () => {
    const now = new Date("2026-03-12T11:34:56.000Z");
    const resolved = resolveWindow({
      last: "5h",
      compare: "previous",
      timezone: "Europe/Amsterdam",
      now,
    });

    expect(resolved.primary?.start.toISOString()).toBe("2026-03-12T06:00:00.000Z");
    expect(resolved.primary?.end.toISOString()).toBe("2026-03-12T11:00:00.000Z");
    expect(resolved.compare?.start.toISOString()).toBe("2026-03-12T01:00:00.000Z");
    expect(resolved.compare?.end.toISOString()).toBe("2026-03-12T06:00:00.000Z");
  });

  test("supports explicit windows", () => {
    const now = new Date("2026-03-12T11:34:56.000Z");
    const resolved = resolveWindow({
      since: "2026-03-10T00:00:00.000Z",
      until: "2026-03-12T00:00:00.000Z",
      compare: "previous",
      timezone: "UTC",
      now,
    });

    expect(resolved.primary?.strategy).toBe("explicit");
    expect(resolved.compare?.start.toISOString()).toBe("2026-03-08T00:00:00.000Z");
    expect(resolved.compare?.end.toISOString()).toBe("2026-03-10T00:00:00.000Z");
  });

  test("rejects mixed last and explicit flags", () => {
    expect(() =>
      resolveWindow({
        last: "24h",
        since: "2026-03-10T00:00:00.000Z",
        compare: "none",
        timezone: "UTC",
      }),
    ).toThrow("--last cannot be combined with --since or --until");
  });
});
