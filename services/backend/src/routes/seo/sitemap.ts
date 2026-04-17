/**
 * `/sitemap.xml` route.
 *
 * Port of `seo_routes.py:sitemap_xml`. Builds `<urlset>` XML byte-equal
 * to Python — `<loc>` is HTML-escaped, `<lastmod>` is ISO 8601 with `Z`
 * suffix (`2026-04-16T12:00:00Z` not `+00:00`).
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getSettings } from "../../config/env";
import { getPool } from "../../db/pool";
import {
  fetchSitemapEvents,
  SITEMAP_MAX_URLS,
  type SitemapEventRow,
} from "../../db/queries/sitemap";
import { coerceJsonObject } from "../../services/seo/json-utils";
import { escapeHtmlAttribute } from "../../services/seo/html-escape";
import {
  buildEventPathFromSearchBlob,
  toAbsoluteUrl,
} from "../../services/seo/url";

const SITEMAP_CACHE_CONTROL = "public, max-age=60, stale-while-revalidate=120";
const SITEMAP_MEDIA_TYPE = "application/xml";

export interface SitemapEntry {
  loc: string;
  lastmod: string | null;
}

function formatLastmod(value: Date | null): string | null {
  if (value === null) return null;
  // `toISOString()` already returns `YYYY-MM-DDTHH:MM:SS.sssZ`. Python
  // omits milliseconds via `isoformat().replace("+00:00", "Z")`. Match
  // that formatting to keep bytes identical.
  const iso = value.toISOString();
  return iso.replace(/\.\d{3}Z$/, "Z");
}

export function buildUrlSetXml(entries: SitemapEntry[]): string {
  const lines: string[] = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
  ];
  for (const entry of entries) {
    lines.push("  <url>");
    lines.push(`    <loc>${escapeHtmlAttribute(entry.loc)}</loc>`);
    if (entry.lastmod) {
      lines.push(`    <lastmod>${escapeHtmlAttribute(entry.lastmod)}</lastmod>`);
    }
    lines.push("  </url>");
  }
  lines.push("</urlset>");
  return lines.join("\n");
}

export function buildSitemapEntries(
  rows: SitemapEventRow[],
  siteUrl: string,
): SitemapEntry[] {
  const entries: SitemapEntry[] = [];
  for (const row of rows) {
    const searchBlob = coerceJsonObject(row.search_blob);
    const path = buildEventPathFromSearchBlob({
      posterId: String(row.poster_id),
      searchBlob,
    });
    entries.push({
      loc: toAbsoluteUrl(path, siteUrl),
      lastmod: formatLastmod(row.lastmod),
    });
  }
  return entries;
}

export function registerSitemapRoute(app: Hono<AppEnv>): void {
  app.get("/sitemap.xml", async () => {
    const settings = getSettings();
    const sql = getPool();
    const rows = await fetchSitemapEvents(sql, { limit: SITEMAP_MAX_URLS });
    const entries = buildSitemapEntries(rows, settings.services.siteUrl);
    const xml = buildUrlSetXml(entries);
    return new Response(xml, {
      status: 200,
      headers: {
        "Content-Type": `${SITEMAP_MEDIA_TYPE}; charset=utf-8`,
        "Cache-Control": SITEMAP_CACHE_CONTROL,
      },
    });
  });
}
