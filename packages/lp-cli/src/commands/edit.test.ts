import { describe, expect, it } from "bun:test";

import { formatEditJsonOutput, splitEditSetFields } from "./edit";

describe("splitEditSetFields", () => {
  it("routes scalar event fields into the flat PATCH payload", () => {
    const { flat, entities } = splitEditSetFields({
      title: "New Title",
      is_sold_out: true,
    });
    expect(flat).toEqual({ title: "New Title", is_sold_out: true });
    expect(entities).toBeNull();
  });

  it("splits entities out for the bulk-replace endpoint", () => {
    const payload = [
      {
        name: "Iguana Death Cult",
        entity_type: "performer",
        links: [
          { type: "spotify", url: "https://open.spotify.com/artist/x" },
        ],
      },
    ];
    const { flat, entities } = splitEditSetFields({
      title: "New Title",
      entities: payload,
    });
    expect(flat).toEqual({ title: "New Title" });
    expect(entities).toEqual(payload);
  });

  it("rejects non-array `entities` with a clear message", () => {
    expect(() => splitEditSetFields({ entities: "nope" })).toThrow(
      /`--set entities=\.\.\.` must be a JSON array/,
    );
  });

  // Regression: pre-fix, `--set` on `edit` silently dropped unknown keys
  // because the backend-side allowlist in event-patch.ts filtered them
  // out with no error. A user typing `--set ticket_status=sold_out` saw
  // "Event updated" and a no-op — indistinguishable from success.
  it("rejects unknown --set keys (no silent drop)", () => {
    expect(() => splitEditSetFields({ ticket_status: "sold_out" })).toThrow(
      /Unknown --set field: `ticket_status`/,
    );
  });
});

// Regression for PR #126 Codex P2: pre-0.5.0, `localpulse edit --set
// title=... --json` emitted the raw PATCH response at top level. Any
// script parsing those fields would break on upgrade if we wrapped it
// in `{event: ...}` unconditionally. Only the new mixed flat+entities
// path needs the wrapper (neither legacy shape can represent both).
describe("formatEditJsonOutput", () => {
  it("returns the raw patch response when only flat fields were updated (legacy shape)", () => {
    const patchResult = { event_updated: true, title: "New Title" };
    expect(formatEditJsonOutput(patchResult, null)).toEqual(patchResult);
  });

  it("returns the raw replace result when only entities were updated", () => {
    const replaced = { status: "replaced" as const, count: 3 };
    expect(formatEditJsonOutput(undefined, replaced)).toEqual(replaced);
  });

  it("wraps both in {event, entities} when both were updated", () => {
    const patchResult = { event_updated: true };
    const replaced = { status: "replaced" as const, count: 2 };
    expect(formatEditJsonOutput(patchResult, replaced)).toEqual({
      event: patchResult,
      entities: replaced,
    });
  });

  it("returns undefined when neither branch ran (nothing to print)", () => {
    expect(formatEditJsonOutput(undefined, null)).toBeUndefined();
  });
});
