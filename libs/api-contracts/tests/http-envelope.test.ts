/**
 * WP-09 canonical error envelope. Every 4xx/5xx body emitted by the
 * backend must parse with `ApiErrorEnvelopeSchema`.
 */

import { describe, expect, test } from "bun:test";

import {
  ApiErrorEnvelopeSchema,
  StructuredErrorDetailSchema,
} from "../src/error/http-envelope";

describe("ApiErrorEnvelopeSchema", () => {
  test("accepts a simple `{ detail: string }` body", () => {
    expect(
      ApiErrorEnvelopeSchema.safeParse({ detail: "Not found" }).success,
    ).toBe(true);
  });

  test("accepts a structured `{ detail: { code, details? } }` body", () => {
    expect(
      ApiErrorEnvelopeSchema.safeParse({
        detail: { code: "draft_not_found" },
      }).success,
    ).toBe(true);
    expect(
      ApiErrorEnvelopeSchema.safeParse({
        detail: { code: "conflict", details: { existing_id: "abc" } },
      }).success,
    ).toBe(true);
  });

  test("accepts a `{ detail, code }` coded body (used by RFC 8628 poller)", () => {
    const parsed = ApiErrorEnvelopeSchema.safeParse({
      detail: "Device pairing pending",
      code: "authorization_pending",
    });
    expect(parsed.success).toBe(true);
    if (parsed.success) {
      expect(parsed.data.code).toBe("authorization_pending");
    }
  });

  test("accepts a 422 body with validation_issues alongside string detail", () => {
    const parsed = ApiErrorEnvelopeSchema.safeParse({
      detail: "Request validation failed",
      validation_issues: [
        { loc: ["body", "name"], msg: "required", type: "missing" },
      ],
    });
    expect(parsed.success).toBe(true);
    if (parsed.success) {
      expect(parsed.data.validation_issues).toHaveLength(1);
    }
  });

  test("rejects a body where detail is an array (the pre-WP drift)", () => {
    expect(
      ApiErrorEnvelopeSchema.safeParse({
        detail: [{ loc: ["body"], msg: "bad" }],
      }).success,
    ).toBe(false);
  });

  test("rejects a body with no detail at all", () => {
    expect(
      ApiErrorEnvelopeSchema.safeParse({ code: "something" }).success,
    ).toBe(false);
  });
});

describe("StructuredErrorDetailSchema", () => {
  test("requires a code, allows optional details", () => {
    expect(StructuredErrorDetailSchema.safeParse({ code: "x" }).success).toBe(
      true,
    );
    expect(
      StructuredErrorDetailSchema.safeParse({
        code: "x",
        details: { a: 1 },
      }).success,
    ).toBe(true);
    expect(StructuredErrorDetailSchema.safeParse({ details: {} }).success).toBe(
      false,
    );
  });
});
