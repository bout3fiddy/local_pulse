/**
 * `/.well-known/api-catalog` — RFC 9727 API catalog.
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
  const manifestLink = {
    href: abs("/.well-known/localpulse/index.json"),
    type: "application/json",
  };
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
        "service-doc": [manifestLink],
        status: [{ href: abs("/mcp/health"), type: "application/json" }],
      },
      {
        anchor: abs("/api/events"),
        "service-doc": [manifestLink],
        status: [{ href: abs("/health"), type: "application/json" }],
      },
      {
        anchor: abs("/catalog.json"),
        "service-doc": [manifestLink],
        status: [{ href: abs("/health"), type: "application/json" }],
      },
    ],
  };
}

export function registerApiCatalogRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/api-catalog", () => {
    const body = JSON.stringify(buildApiCatalog(getSettings().services.siteUrl));
    return new Response(body, {
      status: 200,
      headers: {
        "Content-Type": "application/linkset+json",
        "Cache-Control": API_CATALOG_CACHE_CONTROL,
      },
    });
  });
}
