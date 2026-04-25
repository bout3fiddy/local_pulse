import { describe, expect, it } from "bun:test";

import {
  extractApiErrorMessage,
  formatPydanticErrors,
  isApiResponseBody,
} from "./api-response";

describe("extractApiErrorMessage — string detail (regression)", () => {
  it("returns a plain string detail as-is", () => {
    const msg = extractApiErrorMessage({ detail: "Draft not found" }, "fallback");
    expect(msg).toBe("Draft not found");
  });

  it("returns a plain string error as-is", () => {
    const msg = extractApiErrorMessage({ error: "Something went wrong" }, "fallback");
    expect(msg).toBe("Something went wrong");
  });

  it("falls back when neither detail nor error is a string", () => {
    const msg = extractApiErrorMessage({}, "fallback message");
    expect(msg).toBe("fallback message");
  });
});

describe("extractApiErrorMessage — structured Pydantic errors", () => {
  it("formats a single extra_forbidden error with header", () => {
    const payload = {
      detail: {
        error: "invalid_event_data",
        message: "Event data failed schema validation",
        details: {
          errors: [
            {
              type: "extra_forbidden",
              loc: ["prices"],
              msg: "Extra inputs are not permitted",
              input: 25,
            },
          ],
        },
      },
    };
    const msg = extractApiErrorMessage(payload, "fallback");
    expect(msg).toContain("Event data failed schema validation");
    expect(msg).toContain("prices");
    expect(msg).toContain("unknown field");
  });

  it("formats a missing required field error", () => {
    const payload = {
      detail: {
        message: "Validation failed",
        details: {
          errors: [
            {
              type: "missing",
              loc: ["title"],
              msg: "Field required",
            },
          ],
        },
      },
    };
    const msg = extractApiErrorMessage(payload, "fallback");
    expect(msg).toContain("title");
    expect(msg).toContain("missing required field");
  });

  it("formats string_too_long with the max_length from ctx", () => {
    const payload = {
      detail: {
        message: "Validation failed",
        details: {
          errors: [
            {
              type: "string_too_long",
              loc: ["title"],
              msg: "String should have at most 200 characters",
              ctx: { max_length: 200 },
            },
          ],
        },
      },
    };
    const msg = extractApiErrorMessage(payload, "fallback");
    expect(msg).toContain("title");
    expect(msg).toContain("200");
  });

  it("formats nested loc as field[N].subfield", () => {
    const payload = {
      detail: {
        message: "Validation failed",
        details: {
          errors: [
            {
              type: "extra_forbidden",
              loc: ["entities", 0, "role"],
              msg: "Extra inputs are not permitted",
            },
          ],
        },
      },
    };
    const msg = extractApiErrorMessage(payload, "fallback");
    expect(msg).toContain("entities[0].role");
  });

  it("formats multiple errors — one line each", () => {
    const payload = {
      detail: {
        message: "Validation failed",
        details: {
          errors: [
            { type: "missing", loc: ["title"], msg: "Field required" },
            { type: "extra_forbidden", loc: ["prices"], msg: "Extra inputs are not permitted" },
            {
              type: "string_too_long",
              loc: ["description"],
              msg: "String should have at most 1000 characters",
              ctx: { max_length: 1000 },
            },
          ],
        },
      },
    };
    const msg = extractApiErrorMessage(payload, "fallback");
    const lines = msg.split("\n");
    // One header + 3 error lines
    expect(lines.length).toBeGreaterThanOrEqual(4);
    expect(msg).toContain("title");
    expect(msg).toContain("prices");
    expect(msg).toContain("description");
  });

  it("does NOT suggest corrected field names (structural only)", () => {
    // Guardrail: no "did you mean" hints in error messages.
    const payload = {
      detail: {
        message: "Validation failed",
        details: {
          errors: [
            { type: "extra_forbidden", loc: ["prices"], msg: "Extra inputs are not permitted" },
            { type: "extra_forbidden", loc: ["venue_url"], msg: "Extra inputs are not permitted" },
          ],
        },
      },
    };
    const msg = extractApiErrorMessage(payload, "fallback");
    expect(msg.toLowerCase()).not.toContain("did you mean");
    expect(msg).not.toContain("pricing");
    expect(msg).not.toContain("ticketing_url");
  });

  it("falls back to detail.message when errors array is empty", () => {
    const payload = {
      detail: {
        message: "Validation failed",
        details: { errors: [] },
      },
    };
    const msg = extractApiErrorMessage(payload, "fallback");
    expect(msg).toBe("Validation failed");
  });

  it("falls back to detail.message when no details field", () => {
    const payload = {
      detail: { message: "Draft not ready" },
    };
    const msg = extractApiErrorMessage(payload, "fallback");
    expect(msg).toBe("Draft not ready");
  });

  it("handles unknown structured error type gracefully (uses msg)", () => {
    const payload = {
      detail: {
        details: {
          errors: [
            {
              type: "some_future_error_type",
              loc: ["foo"],
              msg: "Something went wrong in the future",
            },
          ],
        },
      },
    };
    const msg = extractApiErrorMessage(payload, "fallback");
    expect(msg).toContain("foo");
    expect(msg).toContain("Something went wrong in the future");
  });

  it("handles empty loc as (root)", () => {
    const payload = {
      detail: {
        details: {
          errors: [{ type: "model_type", loc: [], msg: "Input should be a valid dictionary" }],
        },
      },
    };
    const msg = extractApiErrorMessage(payload, "fallback");
    expect(msg).toContain("(root)");
  });
});

describe("formatPydanticErrors — type coverage", () => {
  it("returns null for empty input", () => {
    expect(formatPydanticErrors([])).toBeNull();
  });

  it("skips non-object entries", () => {
    const result = formatPydanticErrors(["bad", 42, null]);
    expect(result).toBeNull();
  });

  it("handles int_parsing", () => {
    const result = formatPydanticErrors([
      { type: "int_parsing", loc: ["amount"], msg: "Input should be a valid integer" },
    ]);
    expect(result).toContain("amount");
    expect(result).toContain("integer");
  });

  it("handles datetime_parsing", () => {
    const result = formatPydanticErrors([
      {
        type: "datetime_parsing",
        loc: ["event_datetime_ranges", 0, "start"],
        msg: "Input should be a valid datetime",
      },
    ]);
    expect(result).toContain("event_datetime_ranges[0].start");
    expect(result).toContain("ISO 8601");
  });

  it("handles too_long (list length) with ctx", () => {
    const result = formatPydanticErrors([
      {
        type: "too_long",
        loc: ["tags"],
        msg: "List should have at most 128 items",
        ctx: { max_length: 128 },
      },
    ]);
    expect(result).toContain("tags");
    expect(result).toContain("128");
  });

  it("handles greater_than_equal with ctx.ge", () => {
    const result = formatPydanticErrors([
      {
        type: "greater_than_equal",
        loc: ["pricing", "amount"],
        msg: "Input should be greater than or equal to 0",
        ctx: { ge: 0 },
      },
    ]);
    expect(result).toContain("pricing.amount");
    expect(result).toContain(">= 0");
  });
});

describe("isApiResponseBody", () => {
  it("accepts plain objects", () => {
    expect(isApiResponseBody({})).toBe(true);
    expect(isApiResponseBody({ detail: "x" })).toBe(true);
  });

  it("rejects arrays", () => {
    expect(isApiResponseBody([])).toBe(false);
  });

  it("rejects null", () => {
    expect(isApiResponseBody(null)).toBe(false);
  });

  it("rejects primitives", () => {
    expect(isApiResponseBody("string")).toBe(false);
    expect(isApiResponseBody(42)).toBe(false);
  });
});
