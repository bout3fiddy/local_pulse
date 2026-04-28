import { describe, expect, test } from "bun:test";

import { CHARTER_SECTIONS } from "../docs/charter";
import {
  AUDIT_RULES,
  auditRuleCharterAnchors,
  getAuditRule,
  isAuditRuleId,
} from "./rules";

const KNOWN_SECTION_IDS = new Set(CHARTER_SECTIONS.map((s) => s.id));

describe("AUDIT_RULES", () => {
  test("ids are unique", () => {
    const ids = AUDIT_RULES.map((r) => r.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  test("isAuditRuleId resolves every registered id", () => {
    for (const rule of AUDIT_RULES) {
      expect(isAuditRuleId(rule.id)).toBe(true);
    }
    expect(isAuditRuleId("definitely.not_a_rule")).toBe(false);
  });

  test("every charter_anchor resolves to a CHARTER_SECTIONS id", () => {
    for (const rule of AUDIT_RULES) {
      expect(KNOWN_SECTION_IDS.has(rule.charter_anchor)).toBe(true);
    }
  });

  test("auditRuleCharterAnchors() returns only known section ids", () => {
    for (const anchor of auditRuleCharterAnchors()) {
      expect(KNOWN_SECTION_IDS.has(anchor)).toBe(true);
    }
  });

  test("inline_rule is non-empty for every rule", () => {
    for (const rule of AUDIT_RULES) {
      expect(rule.inline_rule.trim().length).toBeGreaterThan(0);
    }
  });

  test("severity is `block` or `warn`", () => {
    for (const rule of AUDIT_RULES) {
      expect(["block", "warn"]).toContain(rule.severity);
    }
  });

  test("inline_rule does not reference the `drafts guide` subcommand", () => {
    // Inline rule text ships with each finding; it must point only at
    // commands that exist in the current CLI surface.
    for (const rule of AUDIT_RULES) {
      expect(rule.inline_rule).not.toMatch(/drafts guide/);
    }
  });

  test("getAuditRule throws on an unknown id", () => {
    expect(() => getAuditRule("nonexistent.rule_id")).toThrow();
  });

  test("getAuditRule returns the registered entry for every id", () => {
    for (const rule of AUDIT_RULES) {
      expect(getAuditRule(rule.id)).toBe(rule);
    }
  });

  test("re-anchored rules carry their corrected charter section", () => {
    // Pin the anchors to keep agents' deep-links landing on the
    // section that actually explains each gate. A future move back to
    // `architecture` / `specificity` would silently confuse agents
    // following the finding's deep-link.
    expect(getAuditRule("core.title_placeholder").charter_anchor).toBe("integrity");
    expect(getAuditRule("core.no_datetime_range").charter_anchor).toBe("integrity");
    expect(getAuditRule("core.datetime_in_past").charter_anchor).toBe("integrity");
    expect(getAuditRule("discovery.no_event_type").charter_anchor).toBe("tags");
  });
});
