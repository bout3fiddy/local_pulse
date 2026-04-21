import { describe, expect, it } from "bun:test";

import type { EventDraftData } from "@localpulse/api-contracts";

import type { AuditFinding } from "../lib/event-draft-audit";

import {
  buildEditAuditSummary,
  filterKnownEventDataKeys,
  splitDraftSetFields,
} from "./drafts";

describe("splitDraftSetFields", () => {
  it("routes top-level draft fields", () => {
    const { topLevel, eventData } = splitDraftSetFields({
      status: "failed",
      error_message: "boom",
    });
    expect(topLevel).toEqual({ status: "failed", error_message: "boom" });
    expect(eventData).toEqual({});
  });

  it("routes event_data fields by allowlist", () => {
    const { topLevel, eventData } = splitDraftSetFields({
      title: "Hello",
      is_sold_out: true,
    });
    expect(topLevel).toEqual({});
    expect(eventData).toEqual({ title: "Hello", is_sold_out: true });
  });

  it("handles mixed top-level and event_data", () => {
    const { topLevel, eventData } = splitDraftSetFields({
      status: "ready",
      title: "Hello",
    });
    expect(topLevel).toEqual({ status: "ready" });
    expect(eventData).toEqual({ title: "Hello" });
  });

  it("rejects unknown keys with a helpful message", () => {
    expect(() => splitDraftSetFields({ bogus_field: 1 })).toThrow(
      /Unknown --set field: `bogus_field`/,
    );
  });

  it("routes entities into event_data (JSON pass-through; backend normalizes)", () => {
    const { topLevel, eventData } = splitDraftSetFields({
      entities: [
        {
          name: "Iguana Death Cult",
          entity_type: "performer",
          links: [
            { type: "spotify", url: "https://open.spotify.com/artist/x" },
          ],
        },
      ],
    });
    expect(topLevel).toEqual({});
    expect(eventData).toEqual({
      entities: [
        {
          name: "Iguana Death Cult",
          entity_type: "performer",
          links: [
            { type: "spotify", url: "https://open.spotify.com/artist/x" },
          ],
        },
      ],
    });
  });
});

describe("buildEditAuditSummary", () => {
  // Regression: `drafts edit --json` with a null merged event_data (a
  // top-level-only edit whose merged doc failed schema validation) now
  // emits `audit: { pass: false, findings: [], dismissals: [] }` — not
  // `pass: true` — so automation keyed off `audit.pass` never reads a
  // null merge as a clean audit.
  it("reports pass:false when no event_data was audited (top-level-only edit)", () => {
    expect(buildEditAuditSummary(null, [])).toEqual({
      pass: false,
      findings: [],
      dismissals: [],
    });
  });

  it("reports pass:false when the merged event_data failed schema validation", () => {
    const findings: AuditFinding[] = [
      { field: "title", message: "too short", action: "tighten" },
    ];
    expect(buildEditAuditSummary(null, findings)).toEqual({
      pass: false,
      findings: [],
      dismissals: [],
    });
  });

  it("reports pass:false with the audit findings when event_data was audited", () => {
    const merged = { title: "OK" } as unknown as EventDraftData;
    const findings: AuditFinding[] = [
      { field: "description", message: "missing", action: "add one" },
    ];
    expect(buildEditAuditSummary(merged, findings)).toEqual({
      pass: false,
      findings,
      dismissals: [],
    });
  });

  it("reports pass:true with empty findings when event_data audited clean", () => {
    const merged = { title: "OK" } as unknown as EventDraftData;
    expect(buildEditAuditSummary(merged, [])).toEqual({
      pass: true,
      findings: [],
      dismissals: [],
    });
  });
});

describe("filterKnownEventDataKeys", () => {
  // Regression: `drafts edit` used to spread the stored `draft.event_data`
  // directly into the PATCH body. The backend serializer passes stored
  // event_data through as-is on reads, so legacy drafts can carry fields
  // that aren't in the current `.strict()` schema — merging them back
  // produced a 422 even on a simple `--set title=...` edit. The filter
  // drops unknown keys so only schema-recognised fields survive.
  it("drops keys that are not in EventDraftDataSchema", () => {
    const result = filterKnownEventDataKeys({
      title: "Real event",
      venue_name: "Real venue",
      legacy_tier_pricing: [{ tier: "GA", price_eur: 18 }],
      some_removed_field: "gone",
    });
    expect(result).toEqual({
      title: "Real event",
      venue_name: "Real venue",
    });
  });

  it("preserves every schema-known key (including nulls/empty arrays)", () => {
    const result = filterKnownEventDataKeys({
      title: "T",
      venue_name: "V",
      venue_city: null,
      event_type: null,
      tags: [],
      performers: [],
      description: null,
      description_paragraphs: [],
      event_datetime_ranges: [],
      lineup_text: null,
      pricing: null,
      ticketing_url: null,
      embed_urls: [],
      entities: [],
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
    });
    expect(Object.keys(result).sort()).toEqual(
      [
        "description",
        "description_paragraphs",
        "embed_urls",
        "entities",
        "event_datetime_ranges",
        "event_type",
        "is_cancelled",
        "is_postponed",
        "is_sold_out",
        "lineup_text",
        "performers",
        "pricing",
        "tags",
        "ticketing_url",
        "title",
        "venue_city",
        "venue_name",
      ],
    );
  });

  it("returns an empty object when input is empty", () => {
    expect(filterKnownEventDataKeys({})).toEqual({});
  });
});
