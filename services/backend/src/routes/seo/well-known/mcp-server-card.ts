/**
 * `/.well-known/mcp/server-card.json` — agent-discoverable metadata for
 * the Local Pulse MCP server.
 *
 * Schema tracks SEP-1649
 * (https://github.com/modelcontextprotocol/modelcontextprotocol/pull/2127).
 * Transport URL is built from `settings.services.siteUrl` so the card is
 * correct across environments; server info/tool list is sourced from the
 * same constants and registry the dispatcher uses — no duplication.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../../app/createApp";
import { getSettings } from "../../../config/env";
import { recordAgentSurface } from "../../../services/counts/record";
import {
  PROTOCOL_VERSION,
  SERVER_NAME,
  SERVER_VERSION,
  TOOLS_LIST_PAYLOAD,
} from "../../../services/mcp/dispatcher";
import { toAbsoluteUrl } from "../../../services/seo/url";

const MCP_SERVER_CARD_CACHE_CONTROL = "public, max-age=3600";

export interface McpServerCardTool {
  readonly name: string;
  readonly description: string;
  readonly inputSchema: Record<string, unknown>;
  readonly outputSchema: Record<string, unknown>;
}

export interface McpServerCard {
  readonly serverInfo: { readonly name: string; readonly version: string };
  readonly protocolVersion: string;
  readonly transport: { readonly type: "streamable-http"; readonly url: string };
  readonly capabilities: { readonly tools: { readonly listChanged: boolean } };
  readonly tools: ReadonlyArray<McpServerCardTool>;
}

export function buildMcpServerCard(siteUrl: string): McpServerCard {
  return {
    serverInfo: { name: SERVER_NAME, version: SERVER_VERSION },
    protocolVersion: PROTOCOL_VERSION,
    transport: {
      type: "streamable-http",
      url: toAbsoluteUrl("/mcp", siteUrl),
    },
    capabilities: { tools: { listChanged: false } },
    // Same projection MCP `tools/list` returns so the card and the
    // JSON-RPC method agree by construction. SEP-1649 is additive — the
    // `inputSchema` field on each tool entry is spec-compatible.
    tools: TOOLS_LIST_PAYLOAD,
  };
}

export function registerMcpServerCardRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/mcp/server-card.json", (c) => {
    recordAgentSurface("mcp_card");
    c.header("Cache-Control", MCP_SERVER_CARD_CACHE_CONTROL);
    return c.json(buildMcpServerCard(getSettings().services.siteUrl));
  });
}
