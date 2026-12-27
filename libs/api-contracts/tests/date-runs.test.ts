import { describe, expect, test } from "bun:test";

import { DateRangeSchema } from "../src/drafts/event-draft-data";
import { isRun, nextRunStart, runOccurrences, runToIcal } from "../src/shared/date-runs";

const museum = {
  start: "2026-12-27T10:00:00+01:00",
  stop: "2027-04-18T10:00:00+02:00",
  weekdays: [2, 3, 4, 5, 6, 7],
  except: ["2026-12-31", "2027-01-01"],
};

describe("runs", () => {
  test("are on their weekdays only, without the closed days, last day included", () => {
    const days = runOccurrences(museum).map((o) => o.day);
    expect(days.slice(0, 4)).toEqual(["2026-12-27", "2026-12-29", "2026-12-30", "2027-01-02"]);
    expect(days).not.toContain("2027-01-04");
    expect(days.at(-1)).toBe("2027-04-18");
  });

  test("keep their clock time when summer time starts", () => {
    const at = Object.fromEntries(runOccurrences(museum).map((o) => [o.day, o.start]));
    expect(at["2027-03-27"]).toBe("2027-03-27T09:00:00.000Z");
    expect(at["2027-03-28"]).toBe("2027-03-28T08:00:00.000Z");
  });

  test("a long range without weekdays is only a period", () => {
    const period = { start: museum.start, stop: museum.stop };
    expect(isRun(period)).toBe(false);
    expect(runOccurrences(period)).toEqual([]);
  });

  test("give the next start, and none once over", () => {
    expect(nextRunStart([museum], "2026-12-31")).toBe("2027-01-02T09:00:00.000Z");
    expect(nextRunStart([museum], "2027-04-19")).toBeNull();
  });

  test("a long run is worked out only so far ahead", () => {
    const forever = { ...museum, stop: "2035-12-31T10:00:00+01:00" };
    expect(runOccurrences(forever, "2027-01-02").length).toBeLessThan(400);
  });

  test("a day without a time stays a day", () => {
    const run = { start: "2026-12-27", stop: "2026-12-29", weekdays: [1, 2, 7] };
    expect(runOccurrences(run).map((o) => o.start)).toEqual(["2026-12-27", "2026-12-28", "2026-12-29"]);
  });

  test("become one repeating calendar entry", () => {
    const first = runOccurrences(museum, "2026-12-30")[0]!;
    expect(runToIcal(museum, first)).toEqual({
      rrule: "FREQ=WEEKLY;BYDAY=TU,WE,TH,FR,SA,SU;UNTIL=20270418T080000Z",
      exdates: ["20261231T090000Z", "20270101T090000Z"],
    });
  });

  test("need an end and real weekdays to be published", () => {
    expect(DateRangeSchema.safeParse(museum).success).toBe(true);
    expect(DateRangeSchema.safeParse({ ...museum, stop: null }).success).toBe(false);
    expect(DateRangeSchema.safeParse({ ...museum, weekdays: [0] }).success).toBe(false);
    expect(DateRangeSchema.safeParse({ ...museum, weekdays: [] }).success).toBe(false);
  });
});
