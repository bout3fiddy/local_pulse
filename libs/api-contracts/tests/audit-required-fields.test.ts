/**
 * Consistency tests between the structural `AUDIT_REQUIRED_FIELDS` list
 * (machine-readable audit surface for `event-schema.json` annotations) and
 * the prose `AUDIT_CHECKS` list (served at `audit-checks.json`, rendered in
 * charter + CLI help).
 *
 * The two lists live in separate files so callers can consume whichever
 * shape they need without cyclic imports. The risk is drift — someone adds
 * an audit section in the prose but forgets to stamp the new fields
 * structurally (or vice versa). These tests fail loudly when that happens.
 */

import { describe, expect, test } from "bun:test";

import {
  AUDIT_CHECKS,
  AUDIT_REQUIRED_FIELDS,
  auditCheckSections,
  auditRequiredSections,
  buildAuditAnnotationSummary,
  annotatePropertiesWithAudit,
} from "../src/docs";

describe("AUDIT_REQUIRED_FIELDS vs AUDIT_CHECKS", () => {
  test("every section in AUDIT_REQUIRED_FIELDS appears in AUDIT_CHECKS", () => {
    const checkSections = new Set(auditCheckSections());
    for (const section of auditRequiredSections()) {
      expect(checkSections.has(section)).toBe(true);
    }
  });

  test("every field referenced in AUDIT_CHECKS[*].required appears in AUDIT_REQUIRED_FIELDS", () => {
    const structural = new Set(AUDIT_REQUIRED_FIELDS.map((f) => f.field));
    // `required` is markdown prose like "`title`, `venue_name`,
    // `event_datetime_ranges`". Extract backtick-delimited field names.
    for (const check of AUDIT_CHECKS) {
      const mentions = Array.from(check.required.matchAll(/`([a-z_]+)`/g)).map(
        (m) => m[1]!,
      );
      for (const field of mentions) {
        expect({ section: check.section, field, inStructural: structural.has(field) })
          .toEqual({ section: check.section, field, inStructural: true });
      }
    }
  });

  test("OR-group siblings are symmetric (both sides declare the same group)", () => {
    const bySection = new Map<string, string[][]>();
    for (const entry of AUDIT_REQUIRED_FIELDS) {
      if (!entry.one_of) continue;
      if (!bySection.has(entry.section)) bySection.set(entry.section, []);
      bySection.get(entry.section)!.push([...entry.one_of]);
    }
    for (const groups of bySection.values()) {
      // All groups in a section should be deep-equal arrays.
      const serialized = groups.map((g) => g.join("|"));
      expect(new Set(serialized).size).toBe(1);
      // Every field inside the group has to have its own AUDIT_REQUIRED_FIELDS entry.
      const fieldSet = new Set(AUDIT_REQUIRED_FIELDS.map((f) => f.field));
      for (const group of groups) {
        for (const sibling of group) {
          expect(fieldSet.has(sibling)).toBe(true);
        }
      }
    }
  });
});

describe("buildAuditAnnotationSummary", () => {
  // WP-05: `description` and `description_paragraphs` are now BOTH
  // always-required (the legacy `oneOf` group was removed). The only
  // remaining `oneOf` group is `[performers, entities]`, music-gated.
  test("splits always-required vs one_of groups", () => {
    const summary = buildAuditAnnotationSummary({
      auditUrl: "https://example.test/audit.json",
      charterUrl: "https://example.test/charter.md",
    });
    expect(summary.required).toContain("title");
    expect(summary.required).toContain("venue_name");
    expect(summary.required).toContain("event_datetime_ranges");
    expect(summary.required).toContain("description");
    expect(summary.required).toContain("description_paragraphs");
    expect(summary.required).not.toContain("performers");
    expect(summary.one_of).toEqual([["performers", "entities"]]);
    expect(summary.audit_url).toBe("https://example.test/audit.json");
    expect(summary.charter_url).toBe("https://example.test/charter.md");
  });
});

describe("annotatePropertiesWithAudit", () => {
  test("stamps always-required fields with `true`", () => {
    const out = annotatePropertiesWithAudit({
      title: { type: "string" },
      venue_name: { type: "string" },
      unrelated: { type: "number" },
    });
    expect((out.title as Record<string, unknown>)["x-localpulse-audit-required"]).toBe(true);
    expect((out.venue_name as Record<string, unknown>)["x-localpulse-audit-required"]).toBe(true);
    expect(out.unrelated).toEqual({ type: "number" });
  });

  // WP-05: `description` and `description_paragraphs` were promoted out
  // of their previous `oneOf` group — both are now always-required. The
  // `[performers, entities]` group is the only surviving `oneOf` pair.
  test("stamps description fields as always-required, not oneOf", () => {
    const out = annotatePropertiesWithAudit({
      description: { type: "string" },
      description_paragraphs: { type: "array" },
    });
    expect((out.description as Record<string, unknown>)["x-localpulse-audit-required"]).toBe(true);
    expect(
      (out.description_paragraphs as Record<string, unknown>)["x-localpulse-audit-required"],
    ).toBe(true);
  });

  test("stamps performers/entities one_of group with the group id", () => {
    const out = annotatePropertiesWithAudit({
      performers: { type: "array" },
      entities: { type: "array" },
    });
    expect((out.performers as Record<string, unknown>)["x-localpulse-audit-required"]).toBe(
      "performers|entities",
    );
    expect((out.entities as Record<string, unknown>)["x-localpulse-audit-required"]).toBe(
      "performers|entities",
    );
  });

  test("does not mutate the input", () => {
    const input = { title: { type: "string" } };
    annotatePropertiesWithAudit(input);
    expect((input.title as Record<string, unknown>)["x-localpulse-audit-required"]).toBeUndefined();
  });

  test("skips fields not present on the input schema", () => {
    const out = annotatePropertiesWithAudit({ title: { type: "string" } });
    expect(out.venue_name).toBeUndefined();
  });
});
