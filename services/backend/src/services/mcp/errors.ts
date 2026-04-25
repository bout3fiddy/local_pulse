/**
 * MCP error builders — byte-exact JSON-RPC error envelopes.
 *
 * External agents inspect `error.code`, `error.message`, and
 * `error.data.validation_errors[*]`; every field is load-bearing.
 */
import type { z } from "zod";

import { MCP_ERROR_CODES } from "@localpulse/api-contracts";

/** JSON-RPC reserved codes emitted by this surface. */
export const MCP_CODES = {
  PARSE_ERROR: -32700, // Malformed JSON body.
  INVALID_REQUEST: MCP_ERROR_CODES.INVALID_REQUEST, // -32600
  METHOD_NOT_FOUND: MCP_ERROR_CODES.METHOD_NOT_FOUND, // -32601
  INVALID_PARAMS: MCP_ERROR_CODES.INVALID_PARAMS, // -32602
  INTERNAL_ERROR: MCP_ERROR_CODES.INTERNAL_ERROR, // -32603
  // Custom codes. `-32001` is reserved for forward-compatibility but
  // currently only surfaces when a tool handler raises an MCPError with
  // that explicit code. `-32004` is the event-not-found code checked by
  // every external agent.
  CUSTOM_RESERVED: -32001,
  EVENT_NOT_FOUND: -32004,
} as const;

export interface McpErrorPayload {
  readonly code: number;
  readonly message: string;
  readonly httpStatus: number;
  readonly data?: Record<string, unknown>;
}

// ---------------------------------------------------------------------------
// Builders
// ---------------------------------------------------------------------------

export function parseError(): McpErrorPayload {
  return {
    code: MCP_CODES.PARSE_ERROR,
    message: "Parse error",
    httpStatus: 400,
  };
}

export function invalidRequest(message: string): McpErrorPayload {
  return {
    code: MCP_CODES.INVALID_REQUEST,
    message,
    httpStatus: 400,
  };
}

export function methodNotFound(name: string): McpErrorPayload {
  return {
    code: MCP_CODES.METHOD_NOT_FOUND,
    message: `Unknown method: ${name}`,
    httpStatus: 404,
  };
}

export function unknownTool(name: string): McpErrorPayload {
  // Wire contract: MCPError(code=-32601, message="Unknown tool: {name}",
  // http_status=404) for an unknown tool dispatched via tools/call. The
  // exact message text is part of the public MCP contract.
  return {
    code: MCP_CODES.METHOD_NOT_FOUND,
    message: `Unknown tool: ${name}`,
    httpStatus: 404,
  };
}

export function invalidParams(message: string): McpErrorPayload {
  return {
    code: MCP_CODES.INVALID_PARAMS,
    message,
    httpStatus: 400,
  };
}

export function invalidToolArguments(
  toolName: string,
  validationErrors: readonly ValidationErrorItem[],
): McpErrorPayload {
  return {
    code: MCP_CODES.INVALID_PARAMS,
    message: "Invalid tool arguments",
    httpStatus: 400,
    data: {
      error_code: "invalid_tool_arguments",
      tool_name: toolName,
      validation_errors: validationErrors,
    },
  };
}

export function internalError(): McpErrorPayload {
  return {
    code: MCP_CODES.INTERNAL_ERROR,
    message:
      "MCP tool failed unexpectedly (see server logs). Retry safe in 30s; if persistent, this is an ops incident.",
    httpStatus: 500,
  };
}

export function eventNotFound(): McpErrorPayload {
  // Wire contract: code=-32004, http_status=404, data.error_code="event_not_found"
  // are part of the public MCP contract and must not change. The message text
  // is agent-teaching: tells the agent the next useful step instead of a
  // dead-end "not found".
  return {
    code: MCP_CODES.EVENT_NOT_FOUND,
    message:
      "Event not found. If you have a title or venue, try localpulse.search.events instead.",
    httpStatus: 404,
    data: { error_code: "event_not_found" },
  };
}

// ---------------------------------------------------------------------------
// Zod → validation_errors translation
// ---------------------------------------------------------------------------

export interface ValidationErrorItem {
  code: string;
  field: string;
  message: string;
  expected: string | string[] | null;
  received: unknown;
  pydantic_type: string;
}

// Keyed by Zod `issue.code` + sub-discriminator. Each Zod issue collapses
// to a single `pydantic_type` string so downstream agents see a consistent
// taxonomy (field name is part of the wire contract — do not rename).
export function translateZodIssue(
  issue: z.ZodIssue,
  input: unknown,
): ValidationErrorItem {
  const field = formatPath(issue.path);
  const { pydanticType, code, expected } = mapIssue(issue);
  const received = normalizeReceived(readInputAtPath(input, issue.path));
  return {
    code,
    field,
    message: issue.message || "Invalid value",
    expected,
    received,
    pydantic_type: pydanticType,
  };
}

function mapIssue(issue: z.ZodIssue): {
  pydanticType: string;
  code: string;
  expected: string | string[] | null;
} {
  switch (issue.code) {
    case "invalid_type":
      if (issue.received === "undefined") {
        return { pydanticType: "missing", code: "missing_required_field", expected: null };
      }
      return {
        pydanticType: `${issue.expected}_type`,
        code: "invalid_type",
        expected: issue.expected,
      };
    case "invalid_enum_value":
      return {
        pydanticType: "literal_error",
        code: "invalid_enum_value",
        expected: (issue.options ?? []).map(String),
      };
    case "invalid_literal":
      return {
        pydanticType: "literal_error",
        code: "invalid_enum_value",
        expected: [String(issue.expected)],
      };
    case "too_small":
      return {
        pydanticType:
          issue.type === "string"
            ? "string_too_short"
            : issue.type === "array"
              ? "list_too_short"
              : "too_short",
        code: "invalid_length",
        expected: null,
      };
    case "too_big":
      return {
        pydanticType:
          issue.type === "string"
            ? "string_too_long"
            : issue.type === "array"
              ? "list_too_long"
              : "too_long",
        code: "invalid_length",
        expected: null,
      };
    case "unrecognized_keys":
      return {
        pydanticType: "extra_forbidden",
        code: "invalid_value",
        expected: null,
      };
    case "invalid_string":
      return { pydanticType: "string_type", code: "invalid_value", expected: null };
    case "custom":
      return { pydanticType: "value_error", code: "invalid_value", expected: null };
    default:
      return { pydanticType: "value_error", code: "invalid_value", expected: null };
  }
}

function formatPath(path: readonly (string | number)[]): string {
  if (path.length === 0) return "<root>";
  const parts: string[] = [];
  for (const segment of path) {
    if (typeof segment === "number") {
      if (parts.length === 0) parts.push(`[${segment}]`);
      else parts[parts.length - 1] = `${parts[parts.length - 1]}[${segment}]`;
      continue;
    }
    parts.push(parts.length === 0 ? segment : `.${segment}`);
  }
  return parts.join("");
}

function readInputAtPath(
  input: unknown,
  path: readonly (string | number)[],
): unknown {
  let current: unknown = input;
  for (const segment of path) {
    if (current === null || current === undefined) return current;
    if (typeof segment === "number" && Array.isArray(current)) {
      current = current[segment];
    } else if (typeof segment === "string" && typeof current === "object") {
      current = (current as Record<string, unknown>)[segment];
    } else {
      return undefined;
    }
  }
  return current;
}

// Received-value preview bounds (kept low so error payloads stay compact).
const MAX_LIST_PREVIEW_ITEMS = 5;
const MAX_OBJECT_PREVIEW_KEYS = 8;

function normalizeReceived(value: unknown): unknown {
  if (value === null) return null;
  if (value === undefined) return null;
  const t = typeof value;
  if (t === "string" || t === "number" || t === "boolean") return value;
  if (Array.isArray(value)) {
    if (value.length > MAX_LIST_PREVIEW_ITEMS) return `<list len=${value.length}>`;
    return value;
  }
  if (t === "object") {
    const keys = Object.keys(value as Record<string, unknown>);
    if (keys.length > MAX_OBJECT_PREVIEW_KEYS) {
      const preview = keys.slice(0, MAX_OBJECT_PREVIEW_KEYS).join(", ");
      return `<object keys=[${preview}, ...]>`;
    }
    return value;
  }
  return String(value);
}
