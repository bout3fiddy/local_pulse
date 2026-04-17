/**
 * JSON-RPC 2.0 envelope for the Local Pulse MCP surface.
 *
 * Mirrors `src/local_pulse/mcp/protocol/models.py`. Kept JSON-RPC 2.0
 * strict so the FastAPI layer can `.parse()` inbound payloads and
 * respond with well-formed errors.
 */
import { z } from "zod";

export const JsonRpcIdSchema = z.union([z.string(), z.number(), z.null()]);
export type JsonRpcId = z.infer<typeof JsonRpcIdSchema>;

export const JsonRpcRequestSchema = z
  .object({
    jsonrpc: z.literal("2.0"),
    id: JsonRpcIdSchema.optional(),
    method: z.string(),
    params: z.record(z.string(), z.unknown()).optional(),
  })
  // Pydantic model uses extra="allow"; keep tolerance for forward compat.
  .passthrough();

export type JsonRpcRequest = z.infer<typeof JsonRpcRequestSchema>;

export const JsonRpcErrorPayloadSchema = z.object({
  code: z.number().int(),
  message: z.string(),
  data: z.record(z.string(), z.unknown()).optional(),
});

export type JsonRpcErrorPayload = z.infer<typeof JsonRpcErrorPayloadSchema>;

export const JsonRpcSuccessResponseSchema = z.object({
  jsonrpc: z.literal("2.0"),
  id: JsonRpcIdSchema,
  result: z.unknown(),
});

export type JsonRpcSuccessResponse = z.infer<typeof JsonRpcSuccessResponseSchema>;

export const JsonRpcErrorResponseSchema = z.object({
  jsonrpc: z.literal("2.0"),
  id: JsonRpcIdSchema,
  error: JsonRpcErrorPayloadSchema,
});

export type JsonRpcErrorResponse = z.infer<typeof JsonRpcErrorResponseSchema>;

export const ToolCallParamsSchema = z.object({
  name: z.string(),
  arguments: z.record(z.string(), z.unknown()).default({}),
});

export type ToolCallParams = z.infer<typeof ToolCallParamsSchema>;
