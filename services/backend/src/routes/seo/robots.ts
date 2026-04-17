/**
 * `/robots.txt` responder.
 *
 * Port of `seo_routes.py:robots_txt`. The body is byte-exact to Python
 * (trailing newline preserved); the sitemap URL is resolved from
 * `SITE_URL`.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getSettings } from "../../config/env";
import { toAbsoluteUrl } from "../../services/seo/url";

const ROBOTS_CACHE_CONTROL = "public, max-age=3600";

export function registerRobotsRoute(app: Hono<AppEnv>): void {
  app.get("/robots.txt", () => {
    const sitemapUrl = toAbsoluteUrl("/sitemap.xml", getSettings().services.siteUrl);
    const body = [
      "User-agent: *",
      "Allow: /events/",
      "Disallow: /api/",
      "Disallow: /admin/",
      "Disallow: /drafts/",
      "Disallow: /upload",
      "Disallow: /search",
      `Sitemap: ${sitemapUrl}`,
      "",
    ].join("\n");
    return new Response(body, {
      status: 200,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Cache-Control": ROBOTS_CACHE_CONTROL,
      },
    });
  });
}
