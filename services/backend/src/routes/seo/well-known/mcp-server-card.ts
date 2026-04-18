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
import {
  PROTOCOL_VERSION,
  SERVER_NAME,
  SERVER_VERSION,
} from "../../../services/mcp/dispatcher";
import { TOOLS } from "../../../services/mcp/tools/index";
import { toAbsoluteUrl } from "../../../services/seo/url";

const MCP_SERVER_CARD_CACHE_CONTROL = "public, max-age=3600";

export interface McpServerCard {
  readonly serverInfo: { readonly name: string; readonly version: string };
  readonly protocolVersion: string;
  readonly transport: { readonly type: "streamable-http"; readonly url: string };
  readonly capabilities: { readonly tools: { readonly listChanged: boolean } };
  readonly tools: ReadonlyArray<{
    readonly name: string;
    readonly description: string;
  }>;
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
    tools: TOOLS.map((tool) => ({
      name: tool.name,
      description: tool.description,
    })),
  };
}

export function registerMcpServerCardRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/mcp/server-card.json", (c) => {
    c.header("Cache-Control", MCP_SERVER_CARD_CACHE_CONTROL);
    return c.json(buildMcpServerCard(getSettings().services.siteUrl));
  });
}
