/**
 * Cloudflare edge-cache policy for every cacheable GET.
 *
 * Routes keep setting `Cache-Control` for browsers. This middleware adds
 * `Cloudflare-CDN-Cache-Control` (how long the edge keeps the response) and
 * `Cache-Tag` (what a purge drops). Cloudflare strips both before the visitor.
 *
 * Long lifetimes are only safe when a purge can follow a publish or a deploy,
 * so without purge credentials they fall back to minutes.
 */

import type { MiddlewareHandler } from "hono";

import { EDGE_TAG_DATA, EDGE_TAG_PAGE } from "../config/constants";
import { getSettings } from "../config/env";
import { isEdgePurgeConfigured } from "../services/edge-cache/purge";

/** [with purge, without purge], in seconds. */
const PAGE_TTL = [86_400, 60] as const;
// Lists drop past events as time passes, which no purge announces.
const DATA_TTL = [3_600, 300] as const;

const CITY_FEED_RE = /^\/[^/]+\.(?:json|ics)$/;

/** Live event data: changes on publish. */
function isDataPath(path: string): boolean {
  return (
    path === "/api/events" ||
    path.startsWith("/api/events/") ||
    path === "/sitemap.xml" ||
    CITY_FEED_RE.test(path)
  );
}

/** Pages with event data in the document: change on publish and on deploy. */
function isPageWithData(path: string): boolean {
  return path === "/" || path.startsWith("/events/");
}

export function edgeCacheHeaders(): MiddlewareHandler {
  return async (c, next) => {
    await next();
    if (c.req.method !== "GET" && c.req.method !== "HEAD") return;
    if (c.res.status !== 200) return;

    const headers = c.res.headers;
    const browser = headers.get("Cache-Control");
    // Immutable files need no policy; no header or `no-store` means uncacheable.
    if (!browser || /immutable|no-store|private/.test(browser)) return;

    // Cloudflare ignores `Vary: Accept`. On negotiated URLs only the HTML may be
    // stored, or a browser could be handed the Markdown an agent asked for.
    const path = c.req.path;
    const negotiated = /\baccept\b(?!-)/i.test(headers.get("Vary") ?? "");
    const isHtml = (headers.get("Content-Type") ?? "").startsWith("text/html");
    if (negotiated && !isHtml && !/\.(?:json|md)$/.test(path)) {
      headers.set("Cloudflare-CDN-Cache-Control", "no-store");
      return;
    }

    const isData = isDataPath(path);
    const ttls = isData ? DATA_TTL : PAGE_TTL;
    const ttl = isEdgePurgeConfigured(getSettings()) ? ttls[0] : ttls[1];
    const tags = isData
      ? [EDGE_TAG_DATA]
      : isPageWithData(path)
        ? [EDGE_TAG_PAGE, EDGE_TAG_DATA]
        : [EDGE_TAG_PAGE];
    headers.set(
      "Cloudflare-CDN-Cache-Control",
      `public, max-age=${ttl}, stale-while-revalidate=${ttl}`,
    );
    headers.set("Cache-Tag", tags.join(","));
  };
}
