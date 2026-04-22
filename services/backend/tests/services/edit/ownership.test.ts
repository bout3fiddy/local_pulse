/**
 * Unit tests for `services/edit/ownership.ts` pure predicates.
 *
 * Regression coverage:
 *   - mixed-case email round-trip (Alice@Example.com ↔ alice@example.com)
 *     matches via `ownsByEmail` after `normalizeEmail`.
 *   - `isPublishableStatus` accepts both `"enriched"` and `"compiled"`
 *     — the single source of truth that PATCH and DELETE share.
 */

import { describe, expect, test } from "bun:test";

import {
  isPublishableStatus,
  normalizeEmail,
  ownsByEmail,
  PUBLISHABLE_STATUSES,
} from "../../../src/services/edit/ownership";

describe("normalizeEmail()", () => {
  test("lowercases + trims; tolerates null/undefined", () => {
    expect(normalizeEmail("  Alice@Example.com  ")).toBe("alice@example.com");
    expect(normalizeEmail("")).toBe("");
    expect(normalizeEmail(null)).toBe("");
    expect(normalizeEmail(undefined)).toBe("");
  });
});

describe("ownsByEmail()", () => {
  test("mixed-case stored email matches mixed-case caller", () => {
    expect(ownsByEmail("Alice@Example.com", "alice@example.com")).toBe(true);
    expect(ownsByEmail("alice@example.com", "ALICE@EXAMPLE.COM")).toBe(true);
  });

  test("trims whitespace on both sides", () => {
    expect(ownsByEmail("  alice@example.com", "alice@example.com  ")).toBe(
      true,
    );
  });

  test("empty stored email is never owned", () => {
    expect(ownsByEmail(null, "alice@example.com")).toBe(false);
    expect(ownsByEmail("", "alice@example.com")).toBe(false);
    expect(ownsByEmail("   ", "alice@example.com")).toBe(false);
  });

  test("different mailboxes do not match", () => {
    expect(ownsByEmail("bob@example.com", "alice@example.com")).toBe(false);
  });
});

describe("PUBLISHABLE_STATUSES + isPublishableStatus()", () => {
  test("single tuple export contains both enriched and compiled", () => {
    expect([...PUBLISHABLE_STATUSES].sort()).toEqual(["compiled", "enriched"]);
  });

  test("accepts enriched (regression: delete used to reject it)", () => {
    expect(isPublishableStatus("enriched")).toBe(true);
  });

  test("accepts compiled", () => {
    expect(isPublishableStatus("compiled")).toBe(true);
  });

  test("rejects any other status and empty/nullish input", () => {
    expect(isPublishableStatus("pending_enrichment")).toBe(false);
    expect(isPublishableStatus("failed")).toBe(false);
    expect(isPublishableStatus("")).toBe(false);
    expect(isPublishableStatus(null)).toBe(false);
    expect(isPublishableStatus(undefined)).toBe(false);
  });
});
