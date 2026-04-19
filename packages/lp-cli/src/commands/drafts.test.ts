import { describe, expect, it } from "bun:test";

import { splitDraftSetFields } from "./drafts";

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

  it("rejects entities (webapp-managed) as unknown", () => {
    expect(() => splitDraftSetFields({ entities: [] })).toThrow(
      /Entities are managed via the webapp/,
    );
  });
});
