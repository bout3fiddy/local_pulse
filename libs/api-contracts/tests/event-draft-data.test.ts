/**
 * Schema-level refinements on `EventDraftDataSchema`.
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
import {
  EventDraftDataReadSchema,
  EventDraftDataSchema,
} from "../src/drafts/event-draft-data";
import { DraftSchema } from "../src/drafts/draft";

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
  start_time_unknown: false,
  is_music_event: true,
  event_datetime_ranges: [
    { start: "2027-05-21T20:00:00+02:00", stop: "2027-05-21T23:00:00+02:00" },
  ],
};

describe("EventDraftDataSchema — status flag refinements", () => {
  it("accepts the baseline payload", () => {
    expect(() => EventDraftDataSchema.parse(VALID_PAYLOAD)).not.toThrow();
  });

  it("takes a real ISO country code and nothing else", () => {
    const ok = (venue_country: string) =>
      EventDraftDataSchema.safeParse({ ...VALID_PAYLOAD, venue_country }).success;
    expect(["ES", "NL", "LU"].every(ok)).toBe(true);
    expect(["Spain", "es", "XX", "ZZ"].some(ok)).toBe(false);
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

// Regression: the strict `EventDraftDataSchema` is the WRITE contract —
// applied via `validateEventDraftData`, the PATCH body, and the
// publish-time gate. Applying it on READS would brick `drafts list` /
// `drafts edit` / cleanup flows for any historical row that was
// persisted before the refinements existed (an early ingest left ~100
// rows with all three flag combinations true). `EventDraftDataReadSchema`
// strips the `superRefine` and uses the tolerant `PricingSummarySchema`
// so legacy jsonb deserializes; `DraftSchema.event_data` references it.
describe("EventDraftDataReadSchema — tolerant read path for legacy drafts", () => {
  it("accepts is_cancelled && is_sold_out on read", () => {
    const legacy = {
      ...VALID_PAYLOAD,
      is_cancelled: true,
      is_sold_out: true,
    };
    expect(() => EventDraftDataReadSchema.parse(legacy)).not.toThrow();
  });

  it("accepts the all-three-flags-true Melkweg shape on read", () => {
    const legacy = {
      ...VALID_PAYLOAD,
      is_cancelled: true,
      is_sold_out: true,
      is_postponed: true,
    };
    expect(() => EventDraftDataReadSchema.parse(legacy)).not.toThrow();
  });

  it("accepts pricing.free=true with amount>0 on read (write-side refinement only)", () => {
    const legacy = {
      ...VALID_PAYLOAD,
      pricing: { free: true, amount: 12.5, currency: "EUR" },
    };
    expect(() => EventDraftDataReadSchema.parse(legacy)).not.toThrow();
  });

  it("DraftSchema deserializes a legacy draft carrying the rejected combo", () => {
    const draftRow = {
      id: "drafts/u@x.com/abc",
      user_email: "u@x.com",
      created_at: "2026-04-01T12:00:00Z",
      updated_at: "2026-04-01T12:00:00Z",
      event_data: {
        ...VALID_PAYLOAD,
        is_cancelled: true,
        is_sold_out: true,
        is_postponed: true,
      },
    };
    const result = DraftSchema.safeParse(draftRow);
    expect(result.success).toBe(true);
  });
});

describe("start_time_unknown", () => {
  it("needs a ticketing_url so readers can look the time up", () => {
    const draft = { ...VALID_PAYLOAD, start_time_unknown: true };
    expect(EventDraftDataSchema.safeParse({ ...draft, ticketing_url: null }).success).toBe(false);
    expect(
      EventDraftDataSchema.safeParse({ ...draft, ticketing_url: "https://venue.example/show" }).success,
    ).toBe(true);
  });
});
