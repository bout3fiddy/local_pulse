/**
 * Frontend SPA shell loader + head-snippet injector.
 *
 * Port of `seo_routes.py:_read_frontend_index_html` +
 * `render_frontend_index_with_head_snippet`. Reads the Vite-built
 * `index.html` with mtime-based caching (so tests and live reload see
 * updates) and injects a snippet before `</head>`, optionally stripping
 * the baseline OG/Twitter/canonical/WebSite tags first.
 */

import { statSync, readFileSync } from "node:fs";
import { join } from "node:path";

const OG_META_RE =
  /<meta\s+property=["']og:[^"']*["'][^>]*\/?>/gi;
const TWITTER_META_RE =
  /<meta\s+name=["']twitter:[^"']*["'][^>]*\/?>/gi;
const CANONICAL_LINK_RE =
  /<link\s+rel=["']canonical["'][^>]*\/?>/gi;
const WEBSITE_JSONLD_RE =
  /<script\s+type=["']application\/ld\+json["']>[^<]*"@type"\s*:\s*"WebSite"[^<]*<\/script>/gi;
const HEAD_CLOSE_RE = /<\/head>/i;

const cache = new Map<string, { mtimeMs: number; content: string }>();

export function resetHtmlShellCacheForTesting(): void {
  cache.clear();
}

export function readFrontendIndexHtml(indexPath: string): string {
  const stat = statSync(indexPath);
  const mtimeMs = stat.mtimeMs;
  const entry = cache.get(indexPath);
  if (entry && entry.mtimeMs === mtimeMs) return entry.content;
  const content = readFileSync(indexPath, "utf-8");
  cache.set(indexPath, { mtimeMs, content });
  return content;
}

export function stripBaselineSeoTags(document: string): string {
  return document
    .replace(OG_META_RE, "")
    .replace(TWITTER_META_RE, "")
    .replace(CANONICAL_LINK_RE, "")
    .replace(WEBSITE_JSONLD_RE, "");
}

export function insertBeforeHeadClose(document: string, snippet: string): string {
  if (!snippet) return document;
  if (HEAD_CLOSE_RE.test(document)) {
    return document.replace(HEAD_CLOSE_RE, `${snippet}\n</head>`);
  }
  return `${snippet}\n${document}`;
}

export function resolveFrontendIndexPath(distDir: string): string {
  return join(distDir, "index.html");
}

export interface RenderIndexShellOptions {
  distDir: string;
  snippet: string;
  stripBaselineSeo?: boolean;
}

export function renderIndexShell(options: RenderIndexShellOptions): string {
  const indexPath = resolveFrontendIndexPath(options.distDir);
  let doc = readFrontendIndexHtml(indexPath);
  if (options.stripBaselineSeo) doc = stripBaselineSeoTags(doc);
  return insertBeforeHeadClose(doc, options.snippet);
}
