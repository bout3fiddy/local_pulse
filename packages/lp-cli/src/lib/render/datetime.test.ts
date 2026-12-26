import { describe, expect, it } from "bun:test";

import {
  bucketByDate,
  bucketKeyFor,
  formatBucketHeader,
  formatVenueLocalDateTime,
  type BucketKey,
} from "./datetime";
import { makeStyles } from "./styles";

describe("formatVenueLocalDateTime", () => {
  it("says so when only the day is known", () => {
    expect(formatVenueLocalDateTime("2027-01-03")).toBe("Sun Jan 3 · start time not found");
  });

  it("renders an ISO datetime as venue-local with weekday and tz", () => {
    // 2026-05-08T18:00:00.000Z = Fri, 8 May 20:00 CEST in Europe/Amsterdam (DST).
    const out = formatVenueLocalDateTime("2026-05-08T18:00:00.000Z");
    expect(out).toBe("Fri May 8 · 20:00 CEST");
  });

  it("renders winter dates with CET", () => {
    // January is outside DST.
    const out = formatVenueLocalDateTime("2026-01-15T18:00:00.000Z");
    expect(out).toBe("Thu Jan 15 · 19:00 CET");
  });

  it("returns the input verbatim when parsing fails", () => {
    expect(formatVenueLocalDateTime("not a date")).toBe("not a date");
  });

  it("respects an explicit timezone", () => {
    const out = formatVenueLocalDateTime("2026-05-08T18:00:00.000Z", "UTC");
    expect(out).toBe("Fri May 8 · 18:00 UTC");
  });
});

describe("bucketKeyFor", () => {
  // Anchor "now" at 2026-04-27 12:00 UTC = 14:00 CEST.
  const now = new Date("2026-04-27T12:00:00.000Z");

  it("classifies same-day as today", () => {
    expect(bucketKeyFor(now, new Date("2026-04-27T18:00:00.000Z"))).toEqual({ kind: "today" });
  });

  it("classifies next-day as tomorrow", () => {
    expect(bucketKeyFor(now, new Date("2026-04-28T08:00:00.000Z"))).toEqual({ kind: "tomorrow" });
  });

  it("classifies day+2..day+6 as thisWeek", () => {
    expect(bucketKeyFor(now, new Date("2026-04-29T08:00:00.000Z"))).toEqual({ kind: "thisWeek" });
    expect(bucketKeyFor(now, new Date("2026-05-03T08:00:00.000Z"))).toEqual({ kind: "thisWeek" });
  });

  it("classifies day+7..day+13 as nextWeek", () => {
    expect(bucketKeyFor(now, new Date("2026-05-04T08:00:00.000Z"))).toEqual({ kind: "nextWeek" });
    expect(bucketKeyFor(now, new Date("2026-05-10T08:00:00.000Z"))).toEqual({ kind: "nextWeek" });
  });

  it("classifies same-month-but-later as laterThisMonth", () => {
    expect(bucketKeyFor(now, new Date("2026-04-30T08:00:00.000Z"))).toEqual({ kind: "thisWeek" });
    // 2026-04-27 + 14 days = 2026-05-11 → different month → "May" label.
    // To exercise laterThisMonth, anchor now earlier in the month.
    const earlyNow = new Date("2026-04-01T12:00:00.000Z");
    expect(bucketKeyFor(earlyNow, new Date("2026-04-30T08:00:00.000Z"))).toEqual({
      kind: "laterThisMonth",
    });
  });

  it("classifies a future month with the month label", () => {
    const out = bucketKeyFor(now, new Date("2026-08-01T11:30:00.000Z"));
    expect(out).toEqual({ kind: "month", label: "August" });
  });

  it("includes the year when the future month is in a later year", () => {
    const out = bucketKeyFor(now, new Date("2027-03-01T18:00:00.000Z"));
    expect(out).toEqual({ kind: "month", label: "March 2027" });
  });

  // Regression: past events with `--all` were falling through to
  // `laterThisMonth` / `month` (future-tense labels). They now route
  // to the dedicated `past` bucket so the section header reads "Earlier".
  it("classifies any past event as past, not laterThisMonth or month", () => {
    expect(bucketKeyFor(now, new Date("2026-04-25T08:00:00.000Z"))).toEqual({ kind: "past" });
    expect(bucketKeyFor(now, new Date("2026-03-15T08:00:00.000Z"))).toEqual({ kind: "past" });
    expect(bucketKeyFor(now, new Date("2025-12-31T08:00:00.000Z"))).toEqual({ kind: "past" });
  });

  // Regression: `--tz` was passed to the API for filtering but ignored
  // by the renderer. Day-boundary classification now respects the
  // caller-supplied tz.
  it("uses the caller-supplied tz when computing day boundaries", () => {
    // 2026-04-27 23:30 UTC = 2026-04-27 16:30 in Asia/Tokyo (next day) ...
    // actually Tokyo is UTC+9, so 2026-04-27 23:30 UTC = 2026-04-28 08:30 Tokyo.
    // Anchor "now" at 2026-04-27 14:00 Tokyo (= 2026-04-27 05:00 UTC).
    const tokyoNow = new Date("2026-04-27T05:00:00.000Z");
    const event = new Date("2026-04-27T23:30:00.000Z"); // = 2026-04-28 08:30 Tokyo
    expect(bucketKeyFor(tokyoNow, event, "Asia/Tokyo")).toEqual({ kind: "tomorrow" });
    expect(bucketKeyFor(tokyoNow, event, "UTC")).toEqual({ kind: "today" });
  });
});

describe("formatBucketHeader", () => {
  const styles = makeStyles(false);
  it("renders each kind to its label (monochrome)", () => {
    const cases: Array<[BucketKey, string]> = [
      [{ kind: "past" }, "Earlier"],
      [{ kind: "today" }, "Today"],
      [{ kind: "tomorrow" }, "Tomorrow"],
      [{ kind: "thisWeek" }, "This week"],
      [{ kind: "nextWeek" }, "Next week"],
      [{ kind: "laterThisMonth" }, "Later this month"],
      [{ kind: "month", label: "August" }, "August"],
      [{ kind: "undated" }, "Undated"],
    ];
    for (const [key, expected] of cases) {
      expect(formatBucketHeader(key, styles)).toBe(expected);
    }
  });

  it("wraps with ANSI when styles enabled (tripwire)", () => {
    const out = formatBucketHeader({ kind: "today" }, makeStyles(true));
    expect(out).toContain("\x1b[");
    expect(out).toContain("Today");
  });
});

describe("bucketByDate", () => {
  const now = new Date("2026-04-27T12:00:00.000Z");

  it("returns buckets in calendar order even when items arrive by relevance", () => {
    const items = [
      { name: "next-week-evt", iso: "2026-05-08T18:00:00.000Z" },
      { name: "today-evt", iso: "2026-04-27T18:00:00.000Z" },
      { name: "next-week-evt-early", iso: "2026-05-04T18:00:00.000Z" },
      { name: "tomorrow-evt", iso: "2026-04-28T18:00:00.000Z" },
      { name: "aug-evt", iso: "2026-08-01T11:30:00.000Z" },
    ];
    const buckets = bucketByDate(items, (i) => i.iso, now);
    expect(buckets.map((b) => b.key.kind)).toEqual(["today", "tomorrow", "nextWeek", "month"]);
    // Within nextWeek, items are sorted asc by date, not encounter order.
    expect(buckets[2]!.items.map((i) => i.name)).toEqual(["next-week-evt-early", "next-week-evt"]);
  });

  it("orders multiple month buckets by earliest item date", () => {
    const items = [
      { name: "sept-evt", iso: "2026-09-22T18:00:00.000Z" },
      { name: "aug-evt", iso: "2026-08-01T11:30:00.000Z" },
      { name: "july-evt", iso: "2026-07-26T18:00:00.000Z" },
    ];
    const buckets = bucketByDate(items, (i) => i.iso, now);
    expect(buckets.map((b) => (b.key.kind === "month" ? b.key.label : b.key.kind))).toEqual([
      "July",
      "August",
      "September",
    ]);
  });

  it("groups items with null iso into an undated bucket sorted last", () => {
    const items = [
      { name: "undated", iso: null },
      { name: "today-evt", iso: "2026-04-27T18:00:00.000Z" },
    ];
    const buckets = bucketByDate(items, (i) => i.iso, now);
    expect(buckets.map((b) => b.key.kind)).toEqual(["today", "undated"]);
  });
});
