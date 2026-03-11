import { buildMcpUrl } from "./api-url";

export type JsonRpcError = {
  code: number;
  message: string;
  data?: unknown;
};

type ToolCallResponse = {
  result?: {
    structuredContent?: unknown;
  };
  error?: JsonRpcError;
};

type StructuredContent = Record<string, unknown>;

export class McpToolError extends Error {
  readonly httpStatus: number;
  readonly code?: number;
  readonly data?: unknown;

  constructor(message: string, options: { httpStatus: number; code?: number; data?: unknown }) {
    super(message);
    this.name = "McpToolError";
    this.httpStatus = options.httpStatus;
    this.code = options.code;
    this.data = options.data;
  }
}

export async function callMcpTool<T>(
  apiUrl: string,
  toolName: string,
  args: object,
  token?: string,
): Promise<T> {
  const response = await fetch(buildMcpUrl(apiUrl), {
    method: "POST",
    headers: {
      accept: "application/json",
      "content-type": "application/json",
      ...(token ? { authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: `${toolName}-${Date.now()}`,
      method: "tools/call",
      params: {
        name: toolName,
        arguments: args,
      },
    }),
  });

  const rawBody = await response.text();
  const payload = parseToolCallResponse(rawBody);
  if (!payload) {
    throw new McpToolError(
      response.ok ? "MCP server returned a non-JSON response" : `MCP request failed (${response.status})`,
      {
        httpStatus: response.status,
        data: rawBody ? { bodySnippet: rawBody.slice(0, 200) } : undefined,
      },
    );
  }

  if (!response.ok || payload.error) {
    throw new McpToolError(payload.error?.message || `MCP request failed (${response.status})`, {
      httpStatus: response.status,
      code: payload.error?.code,
      data: payload.error?.data,
    });
  }

  const structuredContent = payload.result?.structuredContent ?? {};
  if (!isStructuredContent(structuredContent)) {
    throw new McpToolError("MCP tool returned invalid structured content", {
      httpStatus: response.status,
      data: structuredContent,
    });
  }

  return structuredContent as T;
}

function parseToolCallResponse(rawBody: string): ToolCallResponse | null {
  if (!rawBody.trim()) {
    return null;
  }

  try {
    return JSON.parse(rawBody) as ToolCallResponse;
  } catch {
    return null;
  }
}

function isStructuredContent(value: unknown): value is StructuredContent {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
