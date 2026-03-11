import { afterEach, describe, expect, it, mock } from "bun:test";

import { callMcpTool, McpToolError } from "./mcp-client";

const ORIGINAL_FETCH = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = ORIGINAL_FETCH;
});

describe("mcp-client", () => {
  it("calls the MCP transport and returns structured content", async () => {
    globalThis.fetch = mock(async (input, init) => {
      expect(String(input)).toBe("https://localpulse.nl/mcp");
      expect(init?.headers).toEqual({
        accept: "application/json",
        "content-type": "application/json",
        authorization: "Bearer lp_mcp_11111111-1111-4111-8111-111111111111_secret",
      });

      return new Response(
        JSON.stringify({
          id: 1,
          jsonrpc: "2.0",
          result: {
            structuredContent: {
              version: "v1",
            },
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const result = await callMcpTool<{ version: string }>(
      "https://localpulse.nl",
      "lp.capabilities.get",
      {},
      "lp_mcp_11111111-1111-4111-8111-111111111111_secret",
    );

    expect(result).toEqual({ version: "v1" });
  });

  it("throws for JSON-RPC errors", async () => {
    globalThis.fetch = mock(async () => {
      return new Response(
        JSON.stringify({
          id: 1,
          jsonrpc: "2.0",
          error: {
            code: -32601,
            message: "Unknown tool",
          },
        }),
        { status: 404, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    await expect(callMcpTool("https://localpulse.nl", "lp.unknown", {})).rejects.toThrow(
      "Unknown tool",
    );
  });

  it("surfaces structured MCP error details", async () => {
    globalThis.fetch = mock(async () => {
      return new Response(
        JSON.stringify({
          id: 1,
          jsonrpc: "2.0",
          error: {
            code: -32001,
            message: "Missing Authorization header",
            data: {
              scope: "write",
            },
          },
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    try {
      await callMcpTool("https://localpulse.nl", "lp.search.events", {
        query: "amsterdam",
      });
      throw new Error("expected callMcpTool to throw");
    } catch (error) {
      expect(error).toBeInstanceOf(McpToolError);
      expect((error as McpToolError).httpStatus).toBe(401);
      expect((error as McpToolError).code).toBe(-32001);
      expect((error as McpToolError).data).toEqual({ scope: "write" });
    }
  });

  it("wraps non-JSON MCP failures in McpToolError", async () => {
    globalThis.fetch = mock(async () => {
      return new Response("<html>not found</html>", {
        status: 404,
        headers: { "Content-Type": "text/html" },
      });
    }) as typeof fetch;

    try {
      await callMcpTool("https://localpulse.nl", "lp.search.events", {
        query: "amsterdam",
      });
      throw new Error("expected callMcpTool to throw");
    } catch (error) {
      expect(error).toBeInstanceOf(McpToolError);
      expect((error as McpToolError).message).toBe("MCP request failed (404)");
      expect((error as McpToolError).httpStatus).toBe(404);
      expect((error as McpToolError).data).toEqual({ bodySnippet: "<html>not found</html>" });
    }
  });

  it("rejects non-object structured content", async () => {
    globalThis.fetch = mock(async () => {
      return new Response(
        JSON.stringify({
          id: 1,
          jsonrpc: "2.0",
          result: {
            structuredContent: "oops",
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    await expect(
      callMcpTool("https://localpulse.nl", "lp.capabilities.get", {}),
    ).rejects.toMatchObject({
      message: "MCP tool returned invalid structured content",
      data: "oops",
    });
  });
});
