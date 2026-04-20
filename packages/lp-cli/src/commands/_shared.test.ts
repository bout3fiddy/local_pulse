import { describe, expect, it } from "bun:test";

import type { AuditFinding } from "../lib/event-draft-audit";

import { buildAuditSummary } from "./_shared";

describe("buildAuditSummary", () => {
  // Regression: `drafts create --json --force` and `drafts create --dry-run --json --force`
  // previously emitted `audit.pass: true, findings: []` whenever `--force` bypassed the
  // audit, because `findings.length === 0` was trivially true for a skipped audit.
  // Automation keyed off `audit.pass` could not distinguish a clean draft from a bypass.
  it("omits pass and findings when --force skips the audit", () => {
    expect(buildAuditSummary({ skipped: true, findings: [] })).toEqual({ skipped: true });
  });

  it("still reports skipped:true even if a caller passes stale findings", () => {
    // Defensive: if the caller wires something up wrong and includes findings
    // alongside skipped=true, we still drop them so the signal stays honest.
    const findings: AuditFinding[] = [
      { field: "title", message: "too short", action: "tighten" },
    ];
    expect(buildAuditSummary({ skipped: true, findings })).toEqual({ skipped: true });
  });

  it("reports pass:true with empty findings when audit ran clean", () => {
    expect(buildAuditSummary({ skipped: false, findings: [] })).toEqual({
      skipped: false,
      pass: true,
      findings: [],
    });
  });

  it("reports pass:false and surfaces findings when audit flagged issues", () => {
    const findings: AuditFinding[] = [
      { field: "title", message: "placeholder", action: "rename" },
    ];
    expect(buildAuditSummary({ skipped: false, findings })).toEqual({
      skipped: false,
      pass: false,
      findings,
    });
  });
});
