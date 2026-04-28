/**
 * `/.well-known/localpulse/index.json` — single-fetch capability manifest.
 *
 * The discovery entry point an agent reaches by following the
 * `rel="agent-manifest"` Link header on `GET /`. Lists every machine-readable
 * surface the platform offers (skills, MCP card, api-catalog, event schema,
 * audit checks, charter, event example, events JSON, sitemap, health) plus
 * CLI install/auth pointers and version metadata.
 *
 * The `human_doc` link at `/dev` is intentionally tagged `text/html` and
 * called out as a SolidJS SPA — agents should NOT fetch it expecting prose.
 * They use the structured surfaces listed under `surfaces` instead.
 */

import type { Hono } from "hono";

import { CLI_VERSION } from "@localpulse/cli/docs";
import { DEVICE_CODE, DEVICE_CODE_PATHS } from "@localpulse/api-contracts";

import type { AppEnv } from "../../../../app/createApp";
import { SEO_CACHE_CONTROL } from "../../../../config/constants";
import { getSettings } from "../../../../config/env";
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
    readonly auth: {
      readonly token_format: string;
      readonly env_var: string;
      readonly token_mint_url: string;
      readonly note: string;
      /**
       * RFC 8628 device-code grant — agent-friendly first-pairing path.
       * The CLI calls `initiate_url`, prints the resulting `user_code` to
       * its operator, then polls `poll_url` until the operator approves
       * the pairing in a browser at `verification_uri`.
       */
      readonly device_flow: {
        readonly grant_type: string;
        readonly initiate_url: string;
        readonly poll_url: string;
        readonly verification_uri: string;
        readonly cli_command: string;
        readonly note: string;
      };
    };
  };
}

export function buildCapabilityManifest(siteUrl: string): CapabilityManifest {
  const abs = (path: string): string => toAbsoluteUrl(path, siteUrl);
  const absTemplate = (t: string): string => toAbsoluteTemplateUrl(t, siteUrl);
  return {
    name: "Local Pulse",
    description:
      "Event-poster discovery platform for the Netherlands. Read events via MCP; write events via the localpulse CLI; SEO-indexed event pages at /events/<slug>.",
    site_url: siteUrl,
    version: {
      cli: CLI_VERSION,
      mcp_server: SERVER_VERSION,
      mcp_protocol: PROTOCOL_VERSION,
    },
    human_doc: {
      href: abs("/dev"),
      type: "text/html",
      note: "SolidJS SPA — client-rendered, not machine-fetchable. Agents should use the structured surfaces below; humans visit /dev to mint a CLI token.",
    },
    surfaces: [
      {
        rel: "agent-skills",
        href: abs("/.well-known/agent-skills/index.json"),
        type: "application/json",
        description:
          "Index of agent-skill bodies (one per task: search-events, publish-draft, overview).",
      },
      {
        rel: "mcp",
        href: abs("/mcp"),
        type: "application/json",
        description:
          "MCP JSON-RPC 2.0 over Streamable HTTP. No auth for read tools. Call `initialize` then `tools/list` to retrieve canonical inputSchema.",
      },
      {
        rel: "mcp-server-card",
        href: abs("/.well-known/mcp/server-card.json"),
        type: "application/json",
        description:
          "Server identity, transport URL, capabilities, and per-tool inputSchema (mirrors `tools/list`).",
      },
      {
        rel: "api-catalog",
        href: abs("/.well-known/api-catalog"),
        type: "application/linkset+json",
        description:
          "RFC 9727 link-set listing the MCP and REST API anchors.",
      },
      {
        rel: "event-schema",
        href: abs("/.well-known/localpulse/event-schema.json"),
        type: "application/schema+json",
        description:
          "JSON Schema for the CLI input shape `localpulse events publish` and `drafts lint` accept — nested `description: {intro, lineup_focus, experience_focus}` block. Stays in lock-step with `event-example`. The CLI flattens to the wire payload at the request boundary; direct REST writes to `/api/drafts` are not an agent surface.",
      },
      {
        rel: "audit-checks",
        href: abs("/.well-known/localpulse/audit-checks.json"),
        type: "application/json",
        description:
          "The editorial audit categories the CLI runs before publish (blocking) and on drafts-create (warn).",
      },
      {
        rel: "charter",
        href: abs("/.well-known/localpulse/charter.md"),
        type: "text/markdown; charset=utf-8; variant=GFM",
        description:
          "Editorial draft-quality charter — the canonical prose each audit finding's `charter_anchor` points at.",
      },
      {
        rel: "event-example",
        href: abs("/.well-known/localpulse/event-example.json"),
        type: "application/json",
        description:
          "Minimal CLI input payload that parses against `event-schema` and audits clean after the CLI flattens it to the wire shape. The agent's copy → edit → `localpulse drafts lint event.json` → `events publish` starting point.",
      },
      {
        rel: "events-rest",
        href: abs("/api/events"),
        type: "application/json",
        description:
          "Public read-only events listing. Pagination via `?cursor=...`. Allowed for crawlers (see /robots.txt).",
      },
      {
        rel: "event-page",
        href: absTemplate("/events/{city}/e/{slug}"),
        type: "text/html, application/json, text/markdown; variant=GFM",
        description:
          "Canonical per-event page. Content-negotiated via Accept header. Sibling URLs /events/{city}/e/{slug}.md and /events/{city}/e/{slug}.json bypass negotiation for cache-stable access. `href` is a URI template.",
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
      auth: {
        token_format: "lp_cli_<uuid>_<secret>",
        env_var: "LP_TOKEN",
        token_mint_url: abs("/dev"),
        note: "Two paths to a token: (1) recommended — `localpulse auth login --device` initiates the device-flow below; the human approves once in a browser. (2) manual — operator mints a token at the token-mint URL and pastes it via --token / LP_TOKEN.",
        device_flow: {
          grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
          initiate_url: abs(DEVICE_CODE_PATHS.CODE),
          poll_url: abs(DEVICE_CODE_PATHS.TOKEN),
          verification_uri: abs("/dev"),
          cli_command: "localpulse auth login --device",
          note: "RFC 8628 device authorization grant. Agent POSTs initiate_url to get a user_code + verification_uri_complete, prints both to the operator, then polls poll_url until the operator approves the pairing. The minted lp_cli_* token is delivered straight to the polling CLI; the operator never sees it.",
        },
      },
    },
  };
}

export function registerLocalpulseManifestRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/localpulse/index.json", () => {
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
