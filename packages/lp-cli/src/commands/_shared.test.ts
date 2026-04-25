import { describe, expect, it } from "bun:test";

import type { AuditFinding } from "../lib/audit";

import { buildAuditSummary } from "./_shared";

describe("buildAuditSummary", () => {
  it("reports pass:true with empty findings when audit ran clean", () => {
    expect(buildAuditSummary({ findings: [] })).toEqual({
      pass: true,
      findings: [],
    });
  });

  it("reports pass:false when findings remain", () => {
    const findings: AuditFinding[] = [
      { field: "title", message: "placeholder", action: "rename" },
    ];
    expect(buildAuditSummary({ findings })).toEqual({
      pass: false,
      findings,
    });
  });
});
