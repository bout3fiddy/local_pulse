/**
 * Unit tests for `services/edit/ownership.ts` helpers introduced in
 * WP-03. These exercise the pure predicates (`normalizeEmail`,
 * `ownsByEmail`, `isPublishableStatus`) plus the DB-level
 * `requireOwnership` helper using a postgres.js-shaped `unsafe` stub.
 *
 * Regression coverage:
 *   - mixed-case email round-trip (Alice@Example.com ↔ alice@example.com)
 *     must match via the helper.
 *   - the SQL rendered by `requireOwnership` uses
 *     `LOWER(TRIM(...)) = LOWER(TRIM($N))` on both sides, so callers
 *     never reintroduce a raw `uploaded_by = $1` / `user_email = $N`
 *     comparison.
 *   - `isPublishableStatus` accepts both `"enriched"` and `"compiled"`
 *     — the single source of truth that PATCH and DELETE share.
 */

import { describe, expect, test } from "bun:test";

import {
  isPublishableStatus,
  normalizeEmail,
  ownsByEmail,
  PUBLISHABLE_STATUSES,
  requireOwnership,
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

// postgres.js-shaped `unsafe` stub: captures every invocation and lets
// the test assert on the rendered SQL text as well as behavior.
interface SqlCall {
  readonly text: string;
  readonly params: readonly unknown[];
}

function makeFakeSql(rowsFor: (text: string, params: readonly unknown[]) => unknown[]) {
  const calls: SqlCall[] = [];
  const sql = {
    async unsafe(text: string, params: readonly unknown[]): Promise<unknown[]> {
      calls.push({ text, params });
      return rowsFor(text, params);
    },
  };
  return { sql, calls };
}

describe("requireOwnership()", () => {
  test("renders LOWER(TRIM(...)) = LOWER(TRIM($2)) on the emailColumn", async () => {
    const { sql, calls } = makeFakeSql(() => [{ ok: 1 }]);
    await requireOwnership(sql as never, {
      table: "posters",
      id: "abc",
      userEmail: "Alice@Example.com",
    });
    expect(calls).toHaveLength(1);
    const text = calls[0]!.text.replace(/\s+/g, " ").toLowerCase();
    expect(text).toContain("from posters");
    expect(text).toContain("where poster_id = $1");
    expect(text).toContain(
      "lower(trim(uploaded_by)) = lower(trim($2))",
    );
    // Must never emit the raw form that bypasses `lower_email_indexes`.
    expect(text).not.toContain("uploaded_by = $2");
  });

  test("renders the same normalization for poster_drafts (user_email)", async () => {
    const { sql, calls } = makeFakeSql(() => []);
    await requireOwnership(sql as never, {
      table: "poster_drafts",
      id: "draft-1",
      userEmail: "alice@example.com",
    });
    const text = calls[0]!.text.replace(/\s+/g, " ").toLowerCase();
    expect(text).toContain("from poster_drafts");
    expect(text).toContain("where id = $1");
    expect(text).toContain(
      "lower(trim(user_email)) = lower(trim($2))",
    );
    expect(text).not.toContain("user_email = $2");
  });

  test("true when the stub returns at least one row", async () => {
    const { sql } = makeFakeSql(() => [{ ok: 1 }]);
    const ok = await requireOwnership(sql as never, {
      table: "posters",
      id: "p1",
      userEmail: "alice@example.com",
    });
    expect(ok).toBe(true);
  });

  test("false when the stub returns no rows", async () => {
    const { sql } = makeFakeSql(() => []);
    const ok = await requireOwnership(sql as never, {
      table: "posters",
      id: "p1",
      userEmail: "alice@example.com",
    });
    expect(ok).toBe(false);
  });
});
