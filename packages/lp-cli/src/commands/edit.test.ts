import { describe, expect, it } from "bun:test";

import { splitEditSetFields } from "./edit";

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
