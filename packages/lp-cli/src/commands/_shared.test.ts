import { describe, expect, it } from "bun:test";

import type { AuditFinding } from "../lib/event-draft-audit";

import { buildAuditSummary, type DismissedFinding } from "./_shared";

describe("buildAuditSummary", () => {
  it("reports pass:true with empty findings and no dismissals when audit ran clean", () => {
    expect(buildAuditSummary({ findings: [], dismissals: [] })).toEqual({
      pass: true,
      findings: [],
      dismissals: [],
    });
  });

  it("reports pass:false when findings remain", () => {
    const findings: AuditFinding[] = [
      { field: "title", message: "placeholder", action: "rename" },
    ];
    expect(buildAuditSummary({ findings, dismissals: [] })).toEqual({
      pass: false,
      findings,
      dismissals: [],
    });
  });

  // Regression: `--dismiss-embeds-warning` + clean remainder must NOT
  // read as "pass: true" — a waiver still means the audit had findings.
  // Automation keying off `pass` decides differently for waivered rows.
  it("reports pass:false when dismissals exist even if findings is empty", () => {
    const dismissals: DismissedFinding[] = [
      {
        rule: "embeds",
        reason: "Non-music storytelling night, no canonical media embeds available",
        finding: { field: "embed_urls", message: "missing", action: "fix" },
      },
    ];
    expect(buildAuditSummary({ findings: [], dismissals })).toEqual({
      pass: false,
      findings: [],
      dismissals,
    });
  });
});
