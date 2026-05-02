import { describe, expect, it } from "bun:test";

import type { AuditFinding } from "../lib/audit";

import { buildAuditSummary } from "./_shared";

describe("buildAuditSummary", () => {
  it("reports pass:true with empty findings when audit ran clean", () => {
    expect(buildAuditSummary({ findings: [] })).toEqual({
      pass: true,
      findings: [],
      advisories: [],
    });
  });

  it("reports pass:false when findings remain", () => {
    const findings: AuditFinding[] = [
      { field: "title", message: "placeholder", action: "rename" },
    ];
    expect(buildAuditSummary({ findings })).toEqual({
      pass: false,
      findings,
      advisories: [],
    });
  });

  it("preserves the advisories array when warn-tier findings are present", () => {
    const advisories: AuditFinding[] = [
      { field: "entities", message: "no links", action: "consider adding" },
    ];
    expect(buildAuditSummary({ findings: [], advisories })).toEqual({
      pass: true,
      findings: [],
      advisories,
    });
  });
});
