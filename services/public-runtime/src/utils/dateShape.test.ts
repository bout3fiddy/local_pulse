import { describe, expect, it } from "vitest";
import {
  countScheduleRows,
  deriveDateShape,
  extraDateCount,
  groupMultiDayRuns,
  uniqueZonedDayCount,
} from "./dateShape";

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

  it("returns same-day-slots for two distinct slots on one calendar day", () => {
    const shape = deriveDateShape([
      { start: "2026-05-05T14:00:00Z", stop: "2026-05-05T15:05:00Z" },
      { start: "2026-05-05T18:30:00Z", stop: "2026-05-05T19:35:00Z" },
    ]);
    expect(shape.kind).toBe("same-day-slots");
    if (shape.kind === "same-day-slots") {
      expect(shape.slots).toHaveLength(2);
      expect(shape.slots[0].start).toBe("2026-05-05T14:00:00Z");
      expect(shape.slots[1].start).toBe("2026-05-05T18:30:00Z");
    }
  });

  it("collapses two identical duplicate slots into time-range", () => {
    const shape = deriveDateShape([
      { start: "2026-05-05T14:00:00Z", stop: "2026-05-05T15:05:00Z" },
      { start: "2026-05-05T14:00:00Z", stop: "2026-05-05T15:05:00Z" },
    ]);
    expect(shape.kind).toBe("time-range");
  });

  it("collapses two identical duplicate start-only slots into single", () => {
    const shape = deriveDateShape([
      { start: "2026-05-05T14:00:00Z" },
      { start: "2026-05-05T14:00:00Z" },
    ]);
    expect(shape.kind).toBe("single");
  });

  it("keeps cluster when slots span multiple unique days, even if two share a day", () => {
    const shape = deriveDateShape([
      { start: "2026-05-05T14:00:00Z" },
      { start: "2026-05-05T18:30:00Z" },
      { start: "2026-06-02T19:00:00Z" },
    ]);
    expect(shape.kind).toBe("cluster");
    if (shape.kind === "cluster") {
      expect(shape.ranges).toHaveLength(3);
    }
  });
});

describe("uniqueZonedDayCount", () => {
  it("returns 0 for null/empty", () => {
    expect(uniqueZonedDayCount(null)).toBe(0);
    expect(uniqueZonedDayCount(undefined)).toBe(0);
    expect(uniqueZonedDayCount([])).toBe(0);
  });

  it("returns 1 when all slots share a calendar day", () => {
    expect(
      uniqueZonedDayCount([
        { start: "2026-05-05T14:00:00Z" },
        { start: "2026-05-05T18:30:00Z" },
      ]),
    ).toBe(1);
  });

  it("returns the unique-day count for mixed-day clusters", () => {
    expect(
      uniqueZonedDayCount([
        { start: "2026-05-05T14:00:00Z" },
        { start: "2026-05-05T18:30:00Z" },
        { start: "2026-06-02T19:00:00Z" },
      ]),
    ).toBe(2);
  });

  it("skips slots whose start is invalid", () => {
    expect(
      uniqueZonedDayCount([
        { start: "2026-05-05T14:00:00Z" },
        { start: "not-a-date" },
      ]),
    ).toBe(1);
  });
});

describe("extraDateCount", () => {
  it("returns 0 for null/empty", () => {
    expect(extraDateCount(null)).toBe(0);
    expect(extraDateCount(undefined)).toBe(0);
    expect(extraDateCount([])).toBe(0);
  });

  it("returns unique-zoned-day count minus 1 when ranges are present", () => {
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

  it("returns 0 when multiple ranges share one calendar day", () => {
    expect(
      extraDateCount([
        { start: "2026-05-05T14:00:00Z" },
        { start: "2026-05-05T18:30:00Z" },
      ]),
    ).toBe(0);
  });

  it("falls back to fallbackDatetimes (unique-day semantics) when ranges are unavailable", () => {
    expect(
      extraDateCount(null, [
        "2026-05-05T14:00:00Z",
        "2026-05-06T14:00:00Z",
        "2026-05-07T14:00:00Z",
      ]),
    ).toBe(2);
    expect(extraDateCount(undefined, ["2026-05-05T14:00:00Z"])).toBe(0);
    expect(
      extraDateCount([], [
        "2026-05-05T14:00:00Z",
        "2026-05-06T14:00:00Z",
      ]),
    ).toBe(1);
  });

  it("fallback returns 0 when all datetimes share one day", () => {
    expect(
      extraDateCount(null, [
        "2026-05-05T14:00:00Z",
        "2026-05-05T18:30:00Z",
      ]),
    ).toBe(0);
  });

  it("prefers ranges over fallback when both are available", () => {
    expect(
      extraDateCount([{ start: "2026-06-14T22:00:00Z" }], ["a", "b", "c"]),
    ).toBe(0);
  });
});

describe("groupMultiDayRuns", () => {
  it("returns one uniform group when all ranges share a time signature", () => {
    const groups = groupMultiDayRuns([
      { start: "2026-06-14T22:00:00Z", stop: "2026-06-15T05:00:00Z" },
      { start: "2026-06-15T22:00:00Z", stop: "2026-06-16T05:00:00Z" },
      { start: "2026-06-16T22:00:00Z", stop: "2026-06-17T05:00:00Z" },
    ]);
    expect(groups).toHaveLength(1);
    expect(groups[0].kind).toBe("uniform");
    expect(groups[0].ranges).toHaveLength(3);
  });

  it("splits a uniform run followed by a single anomaly into two groups", () => {
    const groups = groupMultiDayRuns([
      { start: "2026-12-09T13:00:00Z", stop: "2026-12-10T01:00:00Z" },
      { start: "2026-12-10T13:00:00Z", stop: "2026-12-11T01:00:00Z" },
      { start: "2026-12-11T13:00:00Z", stop: "2026-12-12T01:00:00Z" },
      { start: "2026-12-12T13:00:00Z", stop: "2026-12-13T01:00:00Z" },
      { start: "2026-12-13T11:00:00Z", stop: "2026-12-13T22:00:00Z" },
    ]);
    expect(groups).toHaveLength(2);
    expect(groups[0].kind).toBe("uniform");
    expect(groups[0].ranges).toHaveLength(4);
    expect(groups[1].kind).toBe("single");
    expect(groups[1].ranges).toHaveLength(1);
  });

  it("returns one single-kind group per range when all time signatures differ", () => {
    const groups = groupMultiDayRuns([
      { start: "2026-06-14T10:00:00Z", stop: "2026-06-14T12:00:00Z" },
      { start: "2026-06-15T14:00:00Z", stop: "2026-06-15T16:00:00Z" },
      { start: "2026-06-16T18:00:00Z", stop: "2026-06-16T20:00:00Z" },
    ]);
    expect(groups).toHaveLength(3);
    expect(groups.every((g) => g.kind === "single")).toBe(true);
  });

  it("merges two uniform runs separated by an anomaly", () => {
    const groups = groupMultiDayRuns([
      { start: "2026-06-14T10:00:00Z", stop: "2026-06-14T12:00:00Z" },
      { start: "2026-06-15T10:00:00Z", stop: "2026-06-15T12:00:00Z" },
      { start: "2026-06-16T18:00:00Z", stop: "2026-06-16T22:00:00Z" },
      { start: "2026-06-17T10:00:00Z", stop: "2026-06-17T12:00:00Z" },
      { start: "2026-06-18T10:00:00Z", stop: "2026-06-18T12:00:00Z" },
    ]);
    expect(groups).toHaveLength(3);
    expect(groups[0].kind).toBe("uniform");
    expect(groups[0].ranges).toHaveLength(2);
    expect(groups[1].kind).toBe("single");
    expect(groups[2].kind).toBe("uniform");
    expect(groups[2].ranges).toHaveLength(2);
  });

  it("handles start-only ranges (no stop) by signature", () => {
    const groups = groupMultiDayRuns([
      { start: "2026-06-14T10:00:00Z" },
      { start: "2026-06-15T10:00:00Z" },
    ]);
    expect(groups).toHaveLength(1);
    expect(groups[0].kind).toBe("uniform");
  });

  it("returns empty for empty input", () => {
    expect(groupMultiDayRuns([])).toEqual([]);
  });
});

describe("countScheduleRows", () => {
  it("returns 0 for null/empty/single/time-range shapes", () => {
    expect(countScheduleRows(null)).toBe(0);
    expect(countScheduleRows([])).toBe(0);
    expect(countScheduleRows([{ start: "2026-12-05T20:00:00Z" }])).toBe(0);
    expect(
      countScheduleRows([
        { start: "2026-12-12T22:00:00Z", stop: "2026-12-13T05:00:00Z" },
      ]),
    ).toBe(0);
  });

  it("returns grouped count for multi-day shapes", () => {
    // Two days, same time signature → one uniform group → 1 row
    expect(
      countScheduleRows([
        { start: "2026-12-18T13:00:00Z", stop: "2026-12-19T01:00:00Z" },
        { start: "2026-12-19T13:00:00Z", stop: "2026-12-20T01:00:00Z" },
      ]),
    ).toBe(1);
    // Five days, uniform + anomaly → 2 rows
    expect(
      countScheduleRows([
        { start: "2026-12-09T13:00:00Z", stop: "2026-12-10T01:00:00Z" },
        { start: "2026-12-10T13:00:00Z", stop: "2026-12-11T01:00:00Z" },
        { start: "2026-12-11T13:00:00Z", stop: "2026-12-12T01:00:00Z" },
        { start: "2026-12-12T13:00:00Z", stop: "2026-12-13T01:00:00Z" },
        { start: "2026-12-13T11:00:00Z", stop: "2026-12-13T22:00:00Z" },
      ]),
    ).toBe(2);
  });

  it("returns raw range count for cluster shapes", () => {
    expect(
      countScheduleRows([
        { start: "2026-12-02T19:00:00Z" },
        { start: "2026-12-16T19:00:00Z" },
        { start: "2026-12-30T19:00:00Z" },
      ]),
    ).toBe(3);
  });

  it("returns slot count for same-day-slots shapes", () => {
    expect(
      countScheduleRows([
        { start: "2026-05-05T14:00:00Z", stop: "2026-05-05T15:05:00Z" },
        { start: "2026-05-05T18:30:00Z", stop: "2026-05-05T19:35:00Z" },
      ]),
    ).toBe(2);
  });
});
