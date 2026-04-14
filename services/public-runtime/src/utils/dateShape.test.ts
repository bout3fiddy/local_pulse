import { describe, expect, it } from "vitest";
import { deriveDateShape, extraDateCount } from "./dateShape";

describe("deriveDateShape", () => {
  it("returns tba for null/empty ranges", () => {
    expect(deriveDateShape(null).kind).toBe("tba");
    expect(deriveDateShape(undefined).kind).toBe("tba");
    expect(deriveDateShape([]).kind).toBe("tba");
  });

  it("returns single for one range without a stop", () => {
    const shape = deriveDateShape([{ start: "2026-05-21T22:00:00Z" }]);
    expect(shape.kind).toBe("single");
    if (shape.kind === "single") {
      expect(shape.start).toBe("2026-05-21T22:00:00Z");
    }
  });

  it("returns single for one range with stop equal to start", () => {
    const iso = "2026-05-21T22:00:00Z";
    const shape = deriveDateShape([{ start: iso, stop: iso }]);
    expect(shape.kind).toBe("single");
  });

  it("returns time-range for one range with a distinct stop", () => {
    const shape = deriveDateShape([
      { start: "2026-05-23T23:00:00Z", stop: "2026-05-24T06:00:00Z" },
    ]);
    expect(shape.kind).toBe("time-range");
    if (shape.kind === "time-range") {
      expect(shape.start).toBe("2026-05-23T23:00:00Z");
      expect(shape.stop).toBe("2026-05-24T06:00:00Z");
    }
  });

  it("returns multi-day for consecutive calendar days", () => {
    const shape = deriveDateShape([
      { start: "2026-06-14T22:00:00Z" },
      { start: "2026-06-15T22:00:00Z" },
      { start: "2026-06-16T22:00:00Z" },
    ]);
    expect(shape.kind).toBe("multi-day");
    if (shape.kind === "multi-day") {
      expect(shape.ranges.length).toBe(3);
    }
  });

  it("still recognises consecutive days when the input is unsorted", () => {
    const shape = deriveDateShape([
      { start: "2026-06-16T22:00:00Z" },
      { start: "2026-06-14T22:00:00Z" },
      { start: "2026-06-15T22:00:00Z" },
    ]);
    expect(shape.kind).toBe("multi-day");
  });

  it("recognises consecutive days across a month boundary", () => {
    const shape = deriveDateShape([
      { start: "2026-05-31T22:00:00Z" },
      { start: "2026-06-01T22:00:00Z" },
    ]);
    expect(shape.kind).toBe("multi-day");
  });

  it("returns cluster when dates are not consecutive calendar days", () => {
    const shape = deriveDateShape([
      { start: "2026-04-15T19:00:00Z", stop: "2026-04-15T20:30:00Z" },
      { start: "2026-04-29T19:00:00Z", stop: "2026-04-29T20:30:00Z" },
      { start: "2026-05-13T19:00:00Z", stop: "2026-05-13T20:30:00Z" },
    ]);
    expect(shape.kind).toBe("cluster");
  });

  it("returns cluster when there is a one-day gap", () => {
    const shape = deriveDateShape([
      { start: "2026-06-14T22:00:00Z" },
      { start: "2026-06-16T22:00:00Z" },
    ]);
    expect(shape.kind).toBe("cluster");
  });
});

describe("extraDateCount", () => {
  it("returns 0 for null/empty", () => {
    expect(extraDateCount(null)).toBe(0);
    expect(extraDateCount(undefined)).toBe(0);
    expect(extraDateCount([])).toBe(0);
  });

  it("returns ranges.length - 1 when ranges are present", () => {
    expect(extraDateCount([{ start: "2026-06-14T22:00:00Z" }])).toBe(0);
    expect(
      extraDateCount([
        { start: "2026-06-14T22:00:00Z" },
        { start: "2026-06-15T22:00:00Z" },
      ]),
    ).toBe(1);
    expect(
      extraDateCount([
        { start: "2026-06-14T22:00:00Z" },
        { start: "2026-06-15T22:00:00Z" },
        { start: "2026-06-16T22:00:00Z" },
      ]),
    ).toBe(2);
  });

  it("falls back to fallbackDatetimes when ranges are unavailable", () => {
    expect(extraDateCount(null, ["a", "b", "c"])).toBe(2);
    expect(extraDateCount(undefined, ["a"])).toBe(0);
    expect(extraDateCount([], ["a", "b"])).toBe(1);
  });

  it("prefers ranges over fallback when both are available", () => {
    expect(
      extraDateCount([{ start: "2026-06-14T22:00:00Z" }], ["a", "b", "c"]),
    ).toBe(0);
  });
});
