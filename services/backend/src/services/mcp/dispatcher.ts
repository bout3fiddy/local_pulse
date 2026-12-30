/**
 * JSON-RPC 2.0 dispatcher for the `/mcp` endpoint.
 *
 * Methods:
 *   - `initialize`     → echoes `protocolVersion` + server info.
 *   - `ping`           → `{}`.
 *   - `tools/list`     → `{tools: [{name, description, inputSchema}]}`.
 *   - `tools/call`     → validates + executes a registered tool.
 *   - `notifications/*`→ 202 no body (including `initialized`).
 *
 * Parse/dispatch errors surface as JSON-RPC error envelopes with codes
 * `-32700`, `-32600`, `-32601`, `-32602`, `-32603`, `-32004`.
 */
import { ZodError } from "zod";

import {
  JsonRpcRequestSchema,
  type McpToolAnnotations,
  ToolCallParamsSchema,
} from "@localpulse/api-contracts";

import type { McpErrorPayload } from "./errors";
import {
  internalError,
  invalidParams,
  invalidRequest,
  invalidToolArguments,
  methodNotFound,
  parseError,
  translateZodIssue,
  unknownTool,
} from "./errors";
import { toJsonSchema } from "@localpulse/api-contracts";
import {
  type CachedToolPayload,
  buildToolCacheKey,
  mcpToolCache,
} from "./cache";
import { TOOLS, findTool } from "./tools/index";

const PROTOCOL_VERSION = "2025-03-26";
const SERVER_NAME = "local-pulse-mcp";
const SERVER_VERSION = "0.1.0";

export type JsonRpcId = string | number | null;

export type DispatchOutcome =
  | { kind: "notification"; status: 202 }
  | {
      kind: "response";
      status: number;
      body: JsonRpcSuccessBody | JsonRpcErrorBody;
    };

export interface JsonRpcSuccessBody {
  jsonrpc: "2.0";
  id: JsonRpcId;
  result: unknown;
}

export interface JsonRpcErrorBody {
  jsonrpc: "2.0";
  id: JsonRpcId;
  error: {
    code: number;
    message: string;
    data?: Record<string, unknown>;
  };
}

export async function dispatchJsonRpc(rawBody: string): Promise<DispatchOutcome> {
  let parsed: unknown;
  try {
    parsed = JSON.parse(rawBody);
  } catch {
    return toErrorResponse(null, parseError());
  }

  const requestParse = JsonRpcRequestSchema.safeParse(parsed);
  if (!requestParse.success) {
    const rawId = extractRawId(parsed);
    // JSON-RPC 2.0 mandates -32600 for malformed request envelopes.
    return toErrorResponse(
      rawId,
      invalidRequest(summarizeZodError(requestParse.error)),
    );
  }
  const req = requestParse.data;
  const requestId: JsonRpcId = (req.id ?? null) as JsonRpcId;

  // Notifications (including `initialized`) — 202 no body.
  if (req.method === "initialized" || req.method.startsWith("notifications/")) {
    return { kind: "notification", status: 202 };
  }

  try {
    if (req.method === "initialize") {
      return toSuccessResponse(requestId, {
        protocolVersion: PROTOCOL_VERSION,
        serverInfo: { name: SERVER_NAME, version: SERVER_VERSION },
        capabilities: { tools: { listChanged: false } },
      });
    }
    if (req.method === "ping") {
      return toSuccessResponse(requestId, {});
    }
    if (req.method === "tools/list") {
      return toSuccessResponse(requestId, { tools: TOOLS_LIST_PAYLOAD });
    }
    if (req.method === "tools/call") {
      return await dispatchToolCall(requestId, req.params ?? {});
    }
    return toErrorResponse(requestId, methodNotFound(req.method));
  } catch (error) {
    if (isMcpError(error)) return toErrorResponse(requestId, error);
    return toErrorResponse(requestId, internalError());
  }
}

async function dispatchToolCall(
  id: JsonRpcId,
  rawParams: Record<string, unknown>,
): Promise<DispatchOutcome> {
  const paramsParse = ToolCallParamsSchema.safeParse(rawParams);
  if (!paramsParse.success) {
    return toErrorResponse(
      id,
      invalidParams(summarizeZodError(paramsParse.error)),
    );
  }
  const { name, arguments: args } = paramsParse.data;

  const tool = findTool(name);
  if (!tool) return toErrorResponse(id, unknownTool(name));

  const argsParse = tool.inputSchema.safeParse(args);
  if (!argsParse.success) {
    const details = argsParse.error.issues.map((issue) =>
      translateZodIssue(issue, args),
    );
    return toErrorResponse(id, invalidToolArguments(name, details));
  }

  const cacheKey = buildToolCacheKey(name, argsParse.data);
  const cached = mcpToolCache.get(cacheKey);
  if (cached) {
    return toSuccessResponse(id, cached);
  }

  try {
    const result = await tool.handler(argsParse.data);
    const payload: CachedToolPayload = {
      structuredContent: result,
      content: [{ type: "text", text: tool.renderText(result) }],
      isError: false,
    };
    mcpToolCache.set(cacheKey, payload);
    return toSuccessResponse(id, payload);
  } catch (error) {
    if (isMcpError(error)) return toErrorResponse(id, error);
    return toErrorResponse(id, internalError());
  }
}

interface ToolsListEntry {
  readonly name: string;
  readonly title: string;
  readonly annotations: McpToolAnnotations;
  readonly description: string;
  readonly inputSchema: Record<string, unknown>;
  readonly outputSchema: Record<string, unknown>;
}

// `zodToJsonSchema` walks the Zod tree on every call. The set of registered
// `TOOLS` is fixed at module load, so the payload is too — compute once and
// freeze. Both MCP `tools/list` and the `/.well-known/mcp/server-card.json`
// route serve this constant directly. `outputSchema` advertises the response
// contract so agents parse shape from machine-readable JSON Schema, not
// prose samples.
export const TOOLS_LIST_PAYLOAD: readonly ToolsListEntry[] = Object.freeze(
  TOOLS.map((tool) => ({
    name: tool.name,
    title: tool.title,
    annotations: tool.annotations,
    description: tool.description,
    inputSchema: toJsonSchema(tool.inputSchema),
    outputSchema: toJsonSchema(tool.outputSchema),
  })),
);

function toSuccessResponse(id: JsonRpcId, result: unknown): DispatchOutcome {
  return {
    kind: "response",
    status: 200,
    body: { jsonrpc: "2.0", id, result },
  };
}

function toErrorResponse(
  id: JsonRpcId,
  error: McpErrorPayload,
): DispatchOutcome {
  const body: JsonRpcErrorBody = {
    jsonrpc: "2.0",
    id,
    error: { code: error.code, message: error.message },
  };
  if (error.data) body.error.data = error.data;
  return { kind: "response", status: error.httpStatus, body };
}

export function isMcpError(value: unknown): value is McpErrorPayload {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.code === "number" &&
    typeof v.message === "string" &&
    typeof v.httpStatus === "number"
  );
}

function extractRawId(value: unknown): JsonRpcId {
  if (!value || typeof value !== "object") return null;
  const id = (value as Record<string, unknown>).id;
  if (typeof id === "string" || typeof id === "number" || id === null) return id;
  return null;
}

function summarizeZodError(error: ZodError): string {
  // Compress to a single line similar to Pydantic's `str(exc)`.
  return error.issues
    .map((issue) => `${issue.path.join(".") || "<root>"}: ${issue.message}`)
    .join("; ");
}

// Re-export for the registry preview surface (GET /mcp).
export { PROTOCOL_VERSION, SERVER_NAME, SERVER_VERSION };
