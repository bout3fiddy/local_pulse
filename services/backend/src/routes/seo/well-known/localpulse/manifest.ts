/**
 * `/.well-known/localpulse/index.json` — single-fetch capability manifest
 * for the strictly read-only Local Pulse data catalog.
 */

import type { Hono } from "hono";

import { CLI_VERSION } from "@localpulse/cli/docs";

import type { AppEnv } from "../../../../app/createApp";
import { SEO_CACHE_CONTROL } from "../../../../config/constants";
import { getSettings } from "../../../../config/env";
import { recordAgentSurface } from "../../../../services/counts/record";
import {
  PROTOCOL_VERSION,
  SERVER_VERSION,
} from "../../../../services/mcp/dispatcher";
import {
  toAbsoluteTemplateUrl,
  toAbsoluteUrl,
} from "../../../../services/seo/url";

export interface ManifestSurface {
  readonly rel: string;
  readonly href: string;
  readonly type: string;
  readonly description: string;
}

export interface CapabilityManifest {
  readonly name: string;
  readonly description: string;
  readonly site_url: string;
  readonly version: {
    readonly cli: string;
    readonly mcp_server: string;
    readonly mcp_protocol: string;
  };
  readonly human_doc: {
    readonly href: string;
    readonly type: "text/html";
    readonly note: string;
  };
  readonly surfaces: readonly ManifestSurface[];
  readonly cli: {
    readonly package: string;
    readonly registry: string;
    readonly install_global: string;
    readonly run_one_off: string;
    readonly version: string;
    readonly read_only: true;
  };
}

export function buildCapabilityManifest(siteUrl: string): CapabilityManifest {
  const abs = (path: string): string => toAbsoluteUrl(path, siteUrl);
  const absTemplate = (t: string): string => toAbsoluteTemplateUrl(t, siteUrl);
  return {
    name: "Local Pulse",
    description:
      "Read-only structured local-events data catalog for the Netherlands. Consume city JSON/ICS feeds, MCP tools, REST endpoints, or the read-only localpulse CLI.",
    site_url: siteUrl,
    version: {
      cli: CLI_VERSION,
      mcp_server: SERVER_VERSION,
      mcp_protocol: PROTOCOL_VERSION,
    },
    human_doc: {
      href: abs("/dev"),
      type: "text/html",
      note: "SolidJS SPA — client-rendered human documentation for the read-only CLI and MCP server. Agents should use the structured surfaces below.",
    },
    surfaces: [
      {
        rel: "llms-txt",
        href: abs("/llms.txt"),
        type: "text/plain; charset=utf-8",
        description:
          "Plain-text LLM and agent guide listing feeds, MCP, REST, and well-known surfaces.",
      },
      {
        rel: "catalog",
        href: abs("/catalog.json"),
        type: "application/json",
        description:
          "City directory with venue counts, Europe/Amsterdam time-bucket counts, and per-city JSON/ICS feed URLs.",
      },
      {
        rel: "city-feed-json",
        href: absTemplate("/{city}.json"),
        type: "application/json",
        description:
          "Full upcoming structured event list for a city slug (no row cap). `href` is a URI template.",
      },
      {
        rel: "city-feed-ics",
        href: absTemplate("/{city}.ics"),
        type: "text/calendar; charset=utf-8",
        description:
          "RFC 5545 iCalendar subscription feed for a city slug. `href` is a URI template.",
      },
      {
        rel: "agent-skills",
        href: abs("/.well-known/agent-skills/index.json"),
        type: "application/json",
        description:
          "Index of agent-skill bodies (localpulse-overview, browse-events).",
      },
      {
        rel: "mcp",
        href: abs("/mcp"),
        type: "application/json",
        description:
          "Read-only MCP JSON-RPC 2.0 over Streamable HTTP (no auth). Tools: localpulse.cities.list, localpulse.events.list (up to 1000/call), localpulse.events.get_detail.",
      },
      {
        rel: "mcp-server-card",
        href: abs("/.well-known/mcp/server-card.json"),
        type: "application/json",
        description:
          "Server identity, transport URL, capabilities, and per-tool inputSchema/outputSchema (mirrors `tools/list`).",
      },
      {
        rel: "api-catalog",
        href: abs("/.well-known/api-catalog"),
        type: "application/linkset+json",
        description:
          "RFC 9727 link-set listing the catalog, MCP, and REST API anchors.",
      },
      {
        rel: "events-rest",
        href: abs("/api/events"),
        type: "application/json",
        description:
          "Public read-only events listing with city/kind/free/date_from/date_to filters and SQL limit/offset pagination.",
      },
      {
        rel: "event-page",
        href: absTemplate("/events/{city}/e/{slug}"),
        type: "text/html, application/json, text/markdown; variant=GFM",
        description:
          "Canonical per-event page. Content-negotiated via Accept header with `.md` and `.json` sibling URLs.",
      },
      {
        rel: "sitemap",
        href: abs("/sitemap.xml"),
        type: "application/xml",
        description: "Per-event canonical URLs for crawlers.",
      },
      {
        rel: "robots",
        href: abs("/robots.txt"),
        type: "text/plain; charset=utf-8",
        description: "Crawl policy.",
      },
      {
        rel: "health",
        href: abs("/health"),
        type: "application/json",
        description: "Backend liveness probe.",
      },
      {
        rel: "mcp-health",
        href: abs("/mcp/health"),
        type: "application/json",
        description: "MCP endpoint liveness probe.",
      },
    ],
    cli: {
      package: "@localpulse/cli",
      registry: "https://www.npmjs.com/package/@localpulse/cli",
      install_global: "bun add -g @localpulse/cli",
      run_one_off: "bunx @localpulse/cli",
      version: CLI_VERSION,
      read_only: true,
    },
  };
}

export function registerLocalpulseManifestRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/localpulse/index.json", () => {
    recordAgentSurface("manifest");
    const body = JSON.stringify(
      buildCapabilityManifest(getSettings().services.siteUrl),
    );
    return new Response(body, {
      status: 200,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": SEO_CACHE_CONTROL,
      },
    });
  });
}
