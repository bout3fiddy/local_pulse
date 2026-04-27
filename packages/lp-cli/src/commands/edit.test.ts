import { describe, expect, it } from "bun:test";

import { parseArgv } from "../lib/runtime";
import type { ResolvedEnv } from "../lib/runtime";
import { formatEditJsonOutput, runEdit, splitEditSetFields } from "./edit";

const LOCAL_ENV: ResolvedEnv = {
  api_url: "http://localhost:8000",
  auth_optional: true,
};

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

describe("formatEditJsonOutput", () => {
  it("wraps a flat-only update in an edit_applied success envelope", () => {
    const patchResult = { event_updated: true, title: "New Title" };
    expect(formatEditJsonOutput(patchResult, null)).toEqual({
      status: "success",
      code: "edit_applied",
      event: patchResult,
    });
  });

  it("wraps an entities-only update in an edit_applied success envelope", () => {
    const replaced = { status: "replaced" as const, count: 3 };
    expect(formatEditJsonOutput(undefined, replaced)).toEqual({
      status: "success",
      code: "edit_applied",
      entities: replaced,
    });
  });

  it("wraps both event and entities under the same envelope", () => {
    const patchResult = { event_updated: true };
    const replaced = { status: "replaced" as const, count: 2 };
    expect(formatEditJsonOutput(patchResult, replaced)).toEqual({
      status: "success",
      code: "edit_applied",
      event: patchResult,
      entities: replaced,
    });
  });

  it("returns undefined when neither branch ran (nothing to print)", () => {
    expect(formatEditJsonOutput(undefined, null)).toBeUndefined();
  });
});

describe("runEdit usage gating", () => {
  // Why the message must name `events show`: bare `events edit <id>`
  // would otherwise auth-prompt an agent that just wants to read.
  it("rejects `events edit <id>` without --set and points at events show", async () => {
    await expect(runEdit(parseArgv(["abc-123"]), LOCAL_ENV)).rejects.toThrow(
      /requires at least one `--set key=value`.*localpulse events show/s,
    );
  });

  it("rejects bare `events edit <id> --dry-run` (--dry-run requires --set)", async () => {
    await expect(
      runEdit(parseArgv(["abc-123", "--dry-run"]), LOCAL_ENV),
    ).rejects.toThrow(/requires at least one `--set key=value`/);
  });
});
