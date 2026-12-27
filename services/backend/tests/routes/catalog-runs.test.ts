import { describe, expect, test } from "bun:test";
import type { CityCatalogFeed, EventSummary } from "@localpulse/api-contracts";

import { buildCityIcsFeed } from "../../src/routes/catalog";
import { nextRunDate } from "../../src/services/events/search-blob";

const NOW = new Date("2026-12-28T12:00:00Z");
const run = {
  start: "2026-12-01T10:00:00+01:00",
  stop: "2027-02-28T10:00:00+01:00",
  weekdays: [2, 7],
  except: ["2027-01-03"],
};

describe("runs in the calendar feed", () => {
  const feed = (event: Partial<EventSummary>) =>
    buildCityIcsFeed(
      { city: "Madrid", events: [{ poster_id: "p1", title: "Show", ...event }] } as CityCatalogFeed,
      "https://localpulse.nl",
      NOW,
    );

  test("are one repeating entry", () => {
    const ics = feed({
      event_datetime: "2026-12-29T09:00:00.000Z",
      event_datetimes: ["2026-12-01T09:00:00.000Z"],
      runs: [run],
    });
    expect(ics.match(/BEGIN:VEVENT/g)).toHaveLength(1);
    expect(ics).toContain("UID:p1@localpulse.nl\r\n");
    expect(ics).toContain("DTSTART:20261229T090000Z\r\n");
    expect(ics).toContain("RRULE:FREQ=WEEKLY;BYDAY=TU,SU;UNTIL=20270228T090000Z\r\n");
    expect(ics).toContain("EXDATE:20270103T090000Z\r\n");
  });

  test("keep dates outside the run", () => {
    const ics = feed({
      event_datetime: "2026-12-29T09:00:00.000Z",
      event_datetimes: ["2026-12-01T09:00:00.000Z", "2027-03-10T19:00:00.000Z"],
      runs: [run],
    });
    expect(ics.match(/BEGIN:VEVENT/g)).toHaveLength(2);
    expect(ics).toContain("DTSTART:20270310T190000Z\r\n");
  });
});

describe("nextRunDate", () => {
  test("is the next open day, or an earlier single date", () => {
    const blob = { event_datetimes: [run.start], event_datetime_ranges: [run] };
    expect(nextRunDate(blob, NOW)?.toISOString()).toBe("2026-12-29T09:00:00.000Z");
    const extra = { ...blob, event_datetimes: [run.start, "2026-12-28T20:00:00+01:00"] };
    expect(nextRunDate(extra, NOW)?.toISOString()).toBe("2026-12-28T19:00:00.000Z");
  });

  test("leaves events without a run alone", () => {
    expect(nextRunDate({ event_datetimes: [run.start] }, NOW)).toBeNull();
  });
});
