/**
 * Schema-level refinements on `EventDraftDataSchema` (WP-02).
 *
 * Three refinements live on the schema rather than the audit module
 * because the combinations they reject are logically impossible
 * regardless of editorial preference:
 *
 *   - R-STATUS-01: `is_cancelled && is_sold_out`
 *   - R-STATUS-02: `is_cancelled && is_postponed`
 *   - R-PRICE-01:  `pricing.free === true && pricing.amount > 0`
 *     (covered separately in `pricing.test.ts`)
 *
 * Putting them at the wire boundary means every surface (CLI publish,
 * webapp publish form, alternate ingest paths) rejects the bad shape
 * without re-running the audit.
 */
import { describe, expect, it } from "bun:test";

import type { EventDraftData } from "../src/drafts/event-draft-data";
import { EventDraftDataSchema } from "../src/drafts/event-draft-data";

const VALID_PAYLOAD: EventDraftData = {
  title: "Omar Souleyman",
  venue_name: "Melkweg",
  venue_city: "Amsterdam",
  event_type: "concert",
  tags: [],
  description: null,
  description_paragraphs: [],
  performers: [],
  lineup_text: null,
  ticketing_url: null,
  pricing: null,
  embed_urls: [],
  entities: [],
  is_cancelled: false,
  is_sold_out: false,
  is_postponed: false,
  is_music_event: true,
  event_datetime_ranges: [
    { start: "2027-05-21T20:00:00+02:00", stop: "2027-05-21T23:00:00+02:00" },
  ],
};

describe("EventDraftDataSchema — status flag refinements", () => {
  it("accepts the baseline payload", () => {
    expect(() => EventDraftDataSchema.parse(VALID_PAYLOAD)).not.toThrow();
  });

  // R-STATUS-01
  it("rejects is_cancelled && is_sold_out at the schema boundary", () => {
    const result = EventDraftDataSchema.safeParse({
      ...VALID_PAYLOAD,
      is_cancelled: true,
      is_sold_out: true,
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      const paths = result.error.issues.map((i) => i.path.join("."));
      expect(paths).toContain("is_sold_out");
    }
  });

  // R-STATUS-02
  it("rejects is_cancelled && is_postponed at the schema boundary", () => {
    const result = EventDraftDataSchema.safeParse({
      ...VALID_PAYLOAD,
      is_cancelled: true,
      is_postponed: true,
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      const paths = result.error.issues.map((i) => i.path.join("."));
      expect(paths).toContain("is_postponed");
    }
  });

  // Melkweg regression: 100/111 events in the recent ingest had all
  // three flags true. The schema must reject that shape outright.
  it("rejects the all-three-flags-true Melkweg shape", () => {
    const result = EventDraftDataSchema.safeParse({
      ...VALID_PAYLOAD,
      is_cancelled: true,
      is_sold_out: true,
      is_postponed: true,
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      const paths = result.error.issues.map((i) => i.path.join("."));
      expect(paths).toContain("is_sold_out");
      expect(paths).toContain("is_postponed");
    }
  });

  // Negative cases: each flag alone is still legal.
  it("accepts is_cancelled alone", () => {
    expect(() =>
      EventDraftDataSchema.parse({ ...VALID_PAYLOAD, is_cancelled: true }),
    ).not.toThrow();
  });

  it("accepts is_sold_out alone", () => {
    expect(() =>
      EventDraftDataSchema.parse({ ...VALID_PAYLOAD, is_sold_out: true }),
    ).not.toThrow();
  });

  it("accepts is_postponed alone", () => {
    expect(() =>
      EventDraftDataSchema.parse({ ...VALID_PAYLOAD, is_postponed: true }),
    ).not.toThrow();
  });

  it("accepts is_sold_out && is_postponed (audit layer flags this; schema does not)", () => {
    expect(() =>
      EventDraftDataSchema.parse({
        ...VALID_PAYLOAD,
        is_sold_out: true,
        is_postponed: true,
      }),
    ).not.toThrow();
  });
});
