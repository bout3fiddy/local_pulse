/**
 * MCP error data schema — structured `data` payload attached to JSON-RPC
 * error responses. Mirrors `src/local_pulse/mcp/protocol/errors.py` and
 * the validation-error shape emitted by the tool dispatcher.
 */
import { z } from "zod";

/** JSON-RPC 2.0 reserved code map. */
export const MCP_ERROR_CODES = {
  PARSE_ERROR: -32700,
  INVALID_REQUEST: -32600,
  METHOD_NOT_FOUND: -32601,
  INVALID_PARAMS: -32602,
  INTERNAL_ERROR: -32603,
} as const;

export type McpErrorCode = (typeof MCP_ERROR_CODES)[keyof typeof MCP_ERROR_CODES];

export const ValidationErrorSchema = z.object({
  field: z.string(),
  code: z.string(),
  received: z.unknown(),
  expected: z.string(),
});

export type ValidationError = z.infer<typeof ValidationErrorSchema>;

export const McpErrorDataSchema = z
  .object({
    validation_errors: z.array(ValidationErrorSchema).optional(),
  })
  .passthrough();

export type McpErrorData = z.infer<typeof McpErrorDataSchema>;
