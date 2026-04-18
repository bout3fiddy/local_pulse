/**
 * `/.well-known/api-catalog` — RFC 9727 API catalog.
 *
 * Returns `application/linkset+json` with two anchors: the MCP JSON-RPC
 * endpoint (with `service-desc` pointing at the MCP Server Card, a
 * `service-doc` pointing at /dev, and a `status` pointing at
 * /mcp/health); and the public REST events root (service-doc to /dev,
 * status to /health). The REST group omits `service-desc` because there
 * is no OpenAPI spec in-repo — documenting a spec that does not exist
 * would be dishonest and trip agents that follow the link.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../../app/createApp";
import { getSettings } from "../../../config/env";
import { toAbsoluteUrl } from "../../../services/seo/url";

const API_CATALOG_CACHE_CONTROL = "public, max-age=3600";

type LinksetEntry = {
  anchor: string;
  [rel: string]: Array<{ href: string; type?: string }> | string;
};

export interface ApiCatalog {
  readonly linkset: ReadonlyArray<LinksetEntry>;
}

export function buildApiCatalog(siteUrl: string): ApiCatalog {
  const abs = (path: string): string => toAbsoluteUrl(path, siteUrl);
  return {
    linkset: [
      {
        anchor: abs("/mcp"),
        "service-desc": [
          {
            href: abs("/.well-known/mcp/server-card.json"),
            type: "application/json",
          },
        ],
        "service-doc": [{ href: abs("/dev"), type: "text/html" }],
        status: [{ href: abs("/mcp/health"), type: "application/json" }],
      },
      {
        anchor: abs("/api/events"),
        "service-doc": [{ href: abs("/dev"), type: "text/html" }],
        status: [{ href: abs("/health"), type: "application/json" }],
      },
    ],
  };
}

export function registerApiCatalogRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/api-catalog", () => {
    const body = JSON.stringify(buildApiCatalog(getSettings().services.siteUrl));
    // `application/linkset+json` (RFC 9264) — can't use `c.json()`, which
    // forces `application/json` and would trip strict RFC 9727 clients.
    return new Response(body, {
      status: 200,
      headers: {
        "Content-Type": "application/linkset+json",
        "Cache-Control": API_CATALOG_CACHE_CONTROL,
      },
    });
  });
}
