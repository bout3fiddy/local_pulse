import { describe, expect, it } from "bun:test";

import type { EventDraftData } from "@localpulse/api-contracts";

import type { AuditFinding } from "../lib/event-draft-audit";

import { buildEditAuditSummary, splitDraftSetFields } from "./drafts";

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

describe("buildEditAuditSummary", () => {
  // Regression: `drafts edit --json` previously emitted
  // `audit: { skipped: false, pass: true, findings: [] }` whenever only
  // top-level fields (status, metadata, etc.) were updated and no
  // `event_data` audit ran. Automation keyed off `audit.pass` saw a false
  // "clean audit" signal.
  it("reports skipped:true when no event_data was audited (top-level-only edit)", () => {
    expect(buildEditAuditSummary(null, [])).toEqual({ skipped: true });
  });

  it("reports skipped:true when the merged event_data failed schema validation", () => {
    // Defensive: a caller that hands us findings alongside a null merged
    // payload still gets `skipped:true` — the JSON consumer must check
    // `skipped` before trusting `pass`/`findings`.
    const findings: AuditFinding[] = [
      { field: "title", message: "too short", action: "tighten" },
    ];
    expect(buildEditAuditSummary(null, findings)).toEqual({ skipped: true });
  });

  it("reports skipped:false with the audit result when event_data was audited", () => {
    const merged = { title: "OK" } as unknown as EventDraftData;
    const findings: AuditFinding[] = [
      { field: "description", message: "missing", action: "add one" },
    ];
    expect(buildEditAuditSummary(merged, findings)).toEqual({
      skipped: false,
      pass: false,
      findings,
    });
  });

  it("reports skipped:false, pass:true when event_data was audited clean", () => {
    const merged = { title: "OK" } as unknown as EventDraftData;
    expect(buildEditAuditSummary(merged, [])).toEqual({
      skipped: false,
      pass: true,
      findings: [],
    });
  });
});
