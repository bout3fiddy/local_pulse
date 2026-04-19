/**
 * Regression tests for `DateRangeSchema`'s TZ-stable comparison.
 *
 * Codex P2: the schema previously used `Date.parse` on raw values,
 * which interprets naive (offset-free) timestamps in the host local
 * timezone. That made validation nondeterministic — a payload whose
 * `start` is naive and `stop` carries an explicit `+02:00` offset
 * could pass in one environment (e.g. backend running in UTC) and
 * fail in another (CLI in CEST).
 *
 * The fix normalizes naive values as UTC before comparing, so the
 * schema behaves identically regardless of host timezone.
 */

import { describe, expect, it } from "bun:test";

import { DateRangeSchema } from "../src/drafts/event-draft-data";

describe("DateRangeSchema — timezone-stable stop < start comparison", () => {
  it("accepts mixed naive+offset where start < stop under UTC normalization", () => {
    const res = DateRangeSchema.safeParse({
      start: "2026-05-01T10:00:00",
      stop: "2026-05-01T13:00:00+02:00",
    });
    // Naive 10:00 → 10:00 UTC. Stop 13:00+02:00 → 11:00 UTC. 11 > 10 → OK.
    expect(res.success).toBe(true);
  });

  it("rejects mixed naive+offset where start > stop under UTC normalization", () => {
    const res = DateRangeSchema.safeParse({
      start: "2026-05-01T12:00:00",
      stop: "2026-05-01T13:00:00+02:00",
    });
    // Naive 12:00 → 12:00 UTC. Stop 13:00+02:00 → 11:00 UTC. 11 < 12 → reject.
    expect(res.success).toBe(false);
  });

  it("comparison is stable regardless of host local timezone", () => {
    // Independent pairs parsed twice should always return the same
    // verdict. We can't easily manipulate the JS host TZ in-process,
    // but we can pin that the UTC normalization gives us the expected
    // booleans for reference values.
    const okPair = {
      start: "2026-01-01T00:00:00",
      stop: "2026-01-01T00:00:00+00:00",
    };
    const badPair = {
      start: "2026-01-01T12:00:00+00:00",
      stop: "2026-01-01T11:00:00",
    };
    expect(DateRangeSchema.safeParse(okPair).success).toBe(true);
    expect(DateRangeSchema.safeParse(badPair).success).toBe(false);
  });
});
