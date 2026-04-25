/**
 * Parse-smoke tests for the error-envelope helpers.
 *
 * Each helper must produce a body that parses against the canonical
 * `ApiErrorEnvelopeSchema` (`libs/api-contracts/src/error/http-envelope.ts`).
 * Catches typos in the helpers themselves (e.g. dropping `detail` or
 * misnaming `validation_issues`) before they reach the wire.
 *
 * The drift test (`error-responses.drift.test.ts`) covers the call-site
 * surface; this test covers the helpers' construction path.
 */

import { describe, expect, test } from "bun:test";
import { ApiErrorEnvelopeSchema } from "@localpulse/api-contracts";

import {
  codedError,
  simpleError,
  structuredError,
  validationError,
} from "./error-responses";

describe("error-responses helpers parse against ApiErrorEnvelopeSchema", () => {
  test("simpleError", () => {
    const body = simpleError("test message — concrete and actionable");
    const parsed = ApiErrorEnvelopeSchema.safeParse(body);
    expect(parsed.success).toBe(true);
  });

  test("codedError", () => {
    const body = codedError(
      "Device pairing pending — keep polling.",
      "authorization_pending",
    );
    const parsed = ApiErrorEnvelopeSchema.safeParse(body);
    expect(parsed.success).toBe(true);
    if (parsed.success) {
      expect(parsed.data.code).toBe("authorization_pending");
    }
  });

  test("validationError with default detail", () => {
    const body = validationError([
      { loc: ["body", "title"], msg: "required", type: "missing" },
    ]);
    const parsed = ApiErrorEnvelopeSchema.safeParse(body);
    expect(parsed.success).toBe(true);
    if (parsed.success) {
      expect(parsed.data.validation_issues?.length).toBe(1);
    }
  });

  test("validationError with custom detail + hint", () => {
    const body = validationError(
      [{ loc: ["body", "tags"], msg: "too few", type: "value_error" }],
      {
        detail: "Schema validation failed — see issues for the fix.",
        hint: "Tags require >= 3 entries.",
      },
    );
    const parsed = ApiErrorEnvelopeSchema.safeParse(body);
    expect(parsed.success).toBe(true);
    if (parsed.success) {
      expect((parsed.data as { hint?: string }).hint).toBe(
        "Tags require >= 3 entries.",
      );
    }
  });

  test("structuredError with code only", () => {
    const body = structuredError("draft_not_found");
    const parsed = ApiErrorEnvelopeSchema.safeParse(body);
    expect(parsed.success).toBe(true);
    if (parsed.success && typeof parsed.data.detail !== "string") {
      expect(parsed.data.detail.code).toBe("draft_not_found");
      expect(parsed.data.detail.details).toBeUndefined();
      expect(parsed.data.detail.message).toBeUndefined();
    }
  });

  test("structuredError with details", () => {
    const body = structuredError("duplicate_event", {
      poster_id: "abc-123",
      event_url: "/events/x/e/y/",
    });
    const parsed = ApiErrorEnvelopeSchema.safeParse(body);
    expect(parsed.success).toBe(true);
    if (parsed.success && typeof parsed.data.detail !== "string") {
      expect(parsed.data.detail.details).toEqual({
        poster_id: "abc-123",
        event_url: "/events/x/e/y/",
      });
    }
  });

  test("structuredError with message + details", () => {
    const body = structuredError(
      "draft_not_found",
      { draft_id: "abc-123" },
      "Draft abc-123 not found — run `localpulse drafts list --json`.",
    );
    const parsed = ApiErrorEnvelopeSchema.safeParse(body);
    expect(parsed.success).toBe(true);
    if (parsed.success && typeof parsed.data.detail !== "string") {
      expect(parsed.data.detail.message).toContain(
        "Draft abc-123 not found",
      );
      expect(parsed.data.detail.details).toEqual({ draft_id: "abc-123" });
    }
  });
});
