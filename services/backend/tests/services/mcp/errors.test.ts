/**
 * Unit tests for MCP error builders.
 *
 * Locks the byte-exact wire shape: `code`, `message`, `httpStatus`, and
 * `data.error_code` / `data.validation_errors[*]` are all contract.
 */
import { describe, expect, test } from "bun:test";
import { z } from "zod";

import {
  MCP_CODES,
  eventNotFound,
  internalError,
  invalidParams,
  invalidToolArguments,
  methodNotFound,
  parseError,
  translateZodIssue,
  unknownTool,
} from "../../../src/services/mcp/errors";

describe("MCP error builders", () => {
  test("parseError is -32700", () => {
    expect(parseError()).toEqual({
      code: MCP_CODES.PARSE_ERROR,
      message: "Parse error",
      httpStatus: 400,
    });
  });

  test("methodNotFound uses Python message format", () => {
    expect(methodNotFound("foo/bar")).toEqual({
      code: -32601,
      message: "Unknown method: foo/bar",
      httpStatus: 404,
    });
  });

  test("unknownTool uses Python 'Unknown tool:' prefix", () => {
    expect(unknownTool("localpulse.unknown")).toEqual({
      code: -32601,
      message: "Unknown tool: localpulse.unknown",
      httpStatus: 404,
    });
  });

  test("invalidParams carries message verbatim", () => {
    expect(invalidParams("bad timezone")).toEqual({
      code: -32602,
      message: "bad timezone",
      httpStatus: 400,
    });
  });

  test("invalidToolArguments attaches data shape", () => {
    const payload = invalidToolArguments("tool", [
      {
        code: "missing_required_field",
        field: "poster_id",
        message: "Field required",
        expected: null,
        received: null,
        pydantic_type: "missing",
      },
    ]);
    expect(payload.code).toBe(-32602);
    expect(payload.message).toBe("Invalid tool arguments");
    expect(payload.httpStatus).toBe(400);
    expect(payload.data).toEqual({
      error_code: "invalid_tool_arguments",
      tool_name: "tool",
      validation_errors: [
        {
          code: "missing_required_field",
          field: "poster_id",
          message: "Field required",
          expected: null,
          received: null,
          pydantic_type: "missing",
        },
      ],
    });
  });

  test("internalError is -32603", () => {
    expect(internalError()).toEqual({
      code: -32603,
      message:
        "MCP tool failed unexpectedly (see server logs). Retry safe in 30s; if persistent, this is an ops incident.",
      httpStatus: 500,
    });
  });

  test("eventNotFound is -32004 with agent-teaching message + error_code data", () => {
    const payload = eventNotFound();
    expect(payload.code).toBe(-32004);
    expect(payload.httpStatus).toBe(404);
    expect(payload.data).toEqual({ error_code: "event_not_found" });
    // Message must point the agent at the next-useful tool rather than being a dead-end.
    expect(payload.message).toContain("Event not found");
    expect(payload.message).toContain("localpulse.search.events");
  });
});

describe("translateZodIssue", () => {
  const Schema = z
    .object({
      poster_id: z.string().min(8).max(64),
      sections: z.array(z.enum(["event", "poster"])),
      limit: z.number().int().min(1).max(25),
    })
    .strict();

  test("missing field → missing_required_field", () => {
    const result = Schema.safeParse({ sections: ["event"], limit: 5 });
    expect(result.success).toBe(false);
    if (result.success) return;
    const translated = translateZodIssue(result.error.issues[0]!, {
      sections: ["event"],
      limit: 5,
    });
    expect(translated.code).toBe("missing_required_field");
    expect(translated.field).toBe("poster_id");
    expect(translated.pydantic_type).toBe("missing");
  });

  test("enum violation → invalid_enum_value with expected list", () => {
    const result = Schema.safeParse({
      poster_id: "abcdefgh",
      sections: ["bogus"],
      limit: 5,
    });
    expect(result.success).toBe(false);
    if (result.success) return;
    const translated = translateZodIssue(result.error.issues[0]!, {
      poster_id: "abcdefgh",
      sections: ["bogus"],
      limit: 5,
    });
    expect(translated.code).toBe("invalid_enum_value");
    expect(translated.field).toBe("sections[0]");
    expect(translated.expected).toEqual(["event", "poster"]);
    expect(translated.received).toBe("bogus");
  });

  test("too small → invalid_length", () => {
    const result = Schema.safeParse({
      poster_id: "short",
      sections: [],
      limit: 5,
    });
    expect(result.success).toBe(false);
    if (result.success) return;
    const translated = translateZodIssue(result.error.issues[0]!, {
      poster_id: "short",
      sections: [],
      limit: 5,
    });
    expect(translated.code).toBe("invalid_length");
    expect(translated.pydantic_type).toBe("string_too_short");
    expect(translated.field).toBe("poster_id");
    expect(translated.received).toBe("short");
  });
});
