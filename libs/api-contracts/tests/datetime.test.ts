/**
 * Datetime contract regression tests (WP-04).
 *
 * `DateTimeAmsterdam` is the single strict writer schema; `EventDateTimeRead`
 * is the derived permissive read schema. Every value accepted by the
 * writer MUST round-trip unchanged through the reader, and every value
 * rejected by the writer (`Z`, naive) MUST either be rejected earlier in
 * the pipeline or, on the read side, flow through unchanged.
 */

import { describe, expect, it } from "bun:test";

import {
  DateTimeAmsterdam,
  EventDateTimeRead,
} from "../src/shared/datetime";
import { EventDateRangeReadSchema } from "../src/events/detail";
import { DateRangeSchema } from "../src/drafts/event-draft-data";

describe("DateTimeAmsterdam (strict writer)", () => {
  it("accepts an offset-bearing ISO string", () => {
    expect(() => DateTimeAmsterdam.parse("2026-04-16T18:00:00+02:00")).not.toThrow();
    expect(() => DateTimeAmsterdam.parse("2026-04-16T18:00:00-05:30")).not.toThrow();
  });

  it("rejects a Z-suffixed UTC string", () => {
    expect(() => DateTimeAmsterdam.parse("2026-04-16T18:00:00Z")).toThrow();
  });

  it("rejects a naive (no offset) string", () => {
    expect(() => DateTimeAmsterdam.parse("2026-04-16T18:00:00")).toThrow();
  });

  it("rejects a date-only string", () => {
    expect(() => DateTimeAmsterdam.parse("2026-04-16")).toThrow();
  });

  it("rejects a string with a fractional seconds component", () => {
    // Our regex does not accept `.000` — reject to keep the contract tight.
    expect(() => DateTimeAmsterdam.parse("2026-04-16T18:00:00.123+02:00")).toThrow();
  });
});

describe("EventDateTimeRead (permissive read)", () => {
  it("accepts every value the writer accepts (round-trip parity)", () => {
    for (const v of [
      "2026-04-16T18:00:00+02:00",
      "2026-04-16T18:00:00-05:30",
      "2026-12-31T23:59:59+01:00",
    ]) {
      const parsed = EventDateTimeRead.parse(v);
      expect(parsed).toBe(v);
    }
  });

  it("accepts legacy Z-suffixed rows (historical data)", () => {
    const parsed = EventDateTimeRead.parse("2024-01-15T19:30:00Z");
    expect(parsed).toBe("2024-01-15T19:30:00Z");
  });

  it("accepts legacy naive rows (historical data)", () => {
    const parsed = EventDateTimeRead.parse("2024-01-15T19:30:00");
    expect(parsed).toBe("2024-01-15T19:30:00");
  });
});

describe("Read schema accepts writer output verbatim (WP-04 regression)", () => {
  // If the read schema ever drifts from the writer, CLI/webapp payloads
  // would fail to round-trip through the backend's response path. This
  // pins the contract: whatever the writer emits, the reader passes
  // through unchanged.
  const writerSamples = [
    { start: "2026-04-16T18:00:00+02:00" },
    { start: "2026-04-16T18:00:00+02:00", stop: "2026-04-16T23:00:00+02:00" },
    { start: "2026-12-31T23:00:00+01:00", stop: "2027-01-01T02:00:00+01:00" },
  ];

  it.each(writerSamples)("round-trips %p", (sample) => {
    const writerParsed = DateRangeSchema.parse(sample);
    const readerParsed = EventDateRangeReadSchema.parse(sample);
    // Writer preserves the input verbatim; reader accepts it with the
    // same shape. (stop may be undefined on the writer side if omitted.)
    expect(readerParsed.start).toBe(writerParsed.start);
    if (writerParsed.stop != null) {
      expect(readerParsed.stop).toBe(writerParsed.stop);
    }
  });
});
