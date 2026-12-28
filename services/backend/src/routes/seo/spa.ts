/**
 * SPA entrypoint routes — `/`, `/terms`, `/privacy`, and the
 * `/{fullPath}` catch-all fallback.
 *
 * - `/` injects the homepage head snippet (WebSite JSON-LD + OG/Twitter
 *   + Hanko preconnect + optional LCP preload).
 * - `/terms`, `/privacy` inject a `noindex, nofollow` robots tag.
 * - Unknown paths serve the SPA shell unless they look like missing
 *   static assets (contain a dot in the filename) or match a reserved
 *   API/docs root.
 */

import { existsSync, statSync, readFileSync } from "node:fs";
import { join, resolve, normalize, sep } from "node:path";

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import {
  HTML_CACHE_CONTROL,
  PWA_ASSET_CACHE_CONTROL,
  STATIC_CACHE_CONTROL,
} from "../../config/constants";
import { getSettings } from "../../config/env";
import { getPool } from "../../db/pool";
import { fetchFirstPosterUrl } from "../../db/queries/sitemap";
import { recordAgentSurface } from "../../services/counts/record";
import { pickRepresentation } from "../../shared/http/accept";
import {
  MEDIA_TYPE_HTML,
  MEDIA_TYPE_MARKDOWN_GFM,
} from "../../shared/http/media-types";
import {
  buildHomepageHeadSnippet,
  buildLcpPreloadTag,
} from "../../services/seo/head-snippet";
import { buildHomepageMarkdown } from "../../services/seo/homepage-markdown";
import {
  insertBeforeHeadClose,
  readFrontendIndexHtml,
  resolveFrontendIndexPath,
  stripBaselineSeoTags,
} from "../../services/seo/html-shell";

const NOINDEX_HEAD_SNIPPET = '<meta name="robots" content="noindex, nofollow" />';

const RESERVED_SPA_ROOTS = new Set(["api", "ingestion", "mcp"]);

// Unversioned PWA install assets at the dist root — manifest + apple-touch /
// android icons referenced by name from <link rel="manifest"> /
// <link rel="apple-touch-icon"> / manifest.icons, plus favicon.svg which the
// manifest also lists as its first icon. Served with PWA_ASSET_CACHE_CONTROL
// so deploys can update them without waiting for a year-long immutable cache
// to expire on installed PWAs / browser tabs.
const PWA_ROOT_ASSETS = new Set([
  "manifest.webmanifest",
  "apple-touch-icon.png",
  "icon-192.png",
  "icon-512.png",
  "icon-maskable.png",
  "favicon.svg",
]);

// RFC 8288 Link header advertised on GET /. Relative URLs keep the
// header correct across dev/staging/prod. The `agent-manifest` rel is the
// single-fetch entry point an agent should follow first — it lists every
// machine-readable surface (skills, MCP card, api-catalog, event schema,
// audit checks, charter, event example, events JSON, sitemap, health) plus
// CLI install/auth metadata.
export const HOMEPAGE_LINK_HEADER = [
  '</.well-known/localpulse/index.json>; rel="agent-manifest"; type="application/json"',
  '</llms.txt>; rel="alternate"; type="text/plain"',
  '</mcp>; rel="mcp"',
  '</.well-known/mcp/server-card.json>; rel="mcp-server-card"; type="application/json"',
  '</.well-known/api-catalog>; rel="api-catalog"; type="application/linkset+json"',
  '</.well-known/agent-skills/index.json>; rel="agent-skills"; type="application/json"',
  '</sitemap.xml>; rel="sitemap"; type="application/xml"',
  '</dev>; rel="service-doc"; type="text/html"',
  `</>; rel="alternate"; type="${MEDIA_TYPE_MARKDOWN_GFM}"`,
].join(", ");

const HOMEPAGE_OFFERED_MEDIA_TYPES: readonly string[] = [
  MEDIA_TYPE_HTML,
  MEDIA_TYPE_MARKDOWN_GFM,
];

function contentTypeFor(filename: string): string {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".html")) return "text/html; charset=utf-8";
  if (lower.endsWith(".js") || lower.endsWith(".mjs"))
    return "text/javascript; charset=utf-8";
  if (lower.endsWith(".css")) return "text/css; charset=utf-8";
  if (lower.endsWith(".json")) return "application/json; charset=utf-8";
  if (lower.endsWith(".webmanifest"))
    return "application/manifest+json; charset=utf-8";
  if (lower.endsWith(".svg")) return "image/svg+xml";
  if (lower.endsWith(".png")) return "image/png";
  if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg";
  if (lower.endsWith(".webp")) return "image/webp";
  if (lower.endsWith(".ico")) return "image/x-icon";
  if (lower.endsWith(".woff2")) return "font/woff2";
  if (lower.endsWith(".woff")) return "font/woff";
  return "application/octet-stream";
}

function resolveAssetPath(distDir: string, requestPath: string): string | null {
  const root = resolve(distDir);
  const candidate = resolve(join(distDir, requestPath));
  const rootWithSep = root.endsWith(sep) ? root : root + sep;
  if (candidate !== root && !candidate.startsWith(rootWithSep)) return null;
  return candidate;
}

function isReservedSpaPath(fullPath: string): boolean {
  const normalized = fullPath.replace(/^\/+|\/+$/g, "");
  if (!normalized) return false;
  if (RESERVED_SPA_ROOTS.has(normalized)) return true;
  const firstSegment = normalized.split("/", 1)[0]!;
  return RESERVED_SPA_ROOTS.has(firstSegment);
}

function serveStaticFile(path: string, cacheControl: string): Response {
  const data = readFileSync(path);
  const filename = path.split(sep).pop() ?? "";
  return new Response(data, {
    status: 200,
    headers: {
      "Content-Type": contentTypeFor(filename),
      "Cache-Control": cacheControl,
    },
  });
}

function serveShellHtml(
  html: string,
  cacheControl: string,
  options: { linkHeader?: string; negotiated?: boolean } = {},
): Response {
  const headers: Record<string, string> = {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": cacheControl,
  };
  // `Vary: Accept` only on routes that actually content-negotiate (GET /).
  // On non-negotiated routes (/terms, /privacy, /*) it fragments CDN cache
  // by Accept header without purpose.
  if (options.negotiated) headers.Vary = "Accept";
  if (options.linkHeader) headers.Link = options.linkHeader;
  return new Response(html, { status: 200, headers });
}

function serveHomepageMarkdown(body: string, linkHeader: string): Response {
  return new Response(body, {
    status: 200,
    headers: {
      "Content-Type": MEDIA_TYPE_MARKDOWN_GFM,
      "Cache-Control": HTML_CACHE_CONTROL,
      Vary: "Accept",
      Link: linkHeader,
    },
  });
}

export function registerSpaRoutes(app: Hono<AppEnv>): void {
  app.get("/", async (c) => {
    const settings = getSettings();
    const chosen = pickRepresentation(
      c.req.header("accept") ?? null,
      HOMEPAGE_OFFERED_MEDIA_TYPES,
    );

    if (chosen === MEDIA_TYPE_MARKDOWN_GFM) {
      recordAgentSurface("home_md");
      return serveHomepageMarkdown(
        buildHomepageMarkdown(settings.services.siteUrl),
        HOMEPAGE_LINK_HEADER,
      );
    }

    const distDir = settings.services.frontendDistDir;
    const indexPath = resolveFrontendIndexPath(distDir);
    if (!existsSync(indexPath)) {
      return new Response(
        JSON.stringify({ detail: "Frontend unavailable" }),
        {
          status: 503,
          headers: { "Content-Type": "application/json; charset=utf-8" },
        },
      );
    }

    let lcpPreload: string | null = null;
    try {
      const sql = getPool();
      const firstPoster = await fetchFirstPosterUrl(sql);
      if (firstPoster) lcpPreload = buildLcpPreloadTag(firstPoster);
    } catch {
      lcpPreload = null;
    }

    const snippet = buildHomepageHeadSnippet({
      siteUrl: settings.services.siteUrl,
      hankoApiUrl: settings.hanko.apiUrl ?? null,
      lcpPreloadTag: lcpPreload,
    });
    let doc = readFrontendIndexHtml(indexPath);
    doc = stripBaselineSeoTags(doc);
    doc = insertBeforeHeadClose(doc, snippet);
    return serveShellHtml(doc, HTML_CACHE_CONTROL, {
      linkHeader: HOMEPAGE_LINK_HEADER,
      negotiated: true,
    });
  });

  const renderNoindexPage = (): Response => {
    const settings = getSettings();
    const distDir = settings.services.frontendDistDir;
    const indexPath = resolveFrontendIndexPath(distDir);
    if (!existsSync(indexPath)) {
      return new Response(
        JSON.stringify({ detail: "Frontend asset not found" }),
        {
          status: 404,
          headers: { "Content-Type": "application/json; charset=utf-8" },
        },
      );
    }
    let doc = readFrontendIndexHtml(indexPath);
    doc = stripBaselineSeoTags(doc);
    doc = insertBeforeHeadClose(doc, NOINDEX_HEAD_SNIPPET);
    return serveShellHtml(doc, HTML_CACHE_CONTROL);
  };

  app.get("/terms", () => renderNoindexPage());
  app.get("/privacy", () => renderNoindexPage());

  // GET /{fullPath} — SPA fallback for unmatched paths.
  app.get("/*", (c) => {
    const settings = getSettings();
    const distDir = settings.services.frontendDistDir;
    const rawPath = new URL(c.req.url).pathname.replace(/^\/+/, "");
    if (!rawPath) return renderNoindexPage();

    if (isReservedSpaPath(rawPath)) {
      return new Response(JSON.stringify({ detail: "Not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json; charset=utf-8" },
      });
    }

    const candidate = resolveAssetPath(distDir, rawPath);
    if (!candidate) {
      return new Response(JSON.stringify({ detail: "Not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json; charset=utf-8" },
      });
    }
    if (existsSync(candidate) && statSync(candidate).isFile()) {
      const filename = candidate.split(sep).pop()?.toLowerCase() ?? "";
      const cacheControl = PWA_ROOT_ASSETS.has(filename)
        ? PWA_ASSET_CACHE_CONTROL
        : STATIC_CACHE_CONTROL;
      return serveStaticFile(candidate, cacheControl);
    }

    const filename = normalize(rawPath).split(sep).pop() ?? "";
    if (filename.includes(".")) {
      return new Response(JSON.stringify({ detail: "Not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json; charset=utf-8" },
      });
    }

    // Unknown SPA path — fall back to shell with no SEO snippet.
    const indexPath = resolveFrontendIndexPath(distDir);
    if (!existsSync(indexPath)) {
      return new Response(JSON.stringify({ detail: "Not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json; charset=utf-8" },
      });
    }
    const doc = readFrontendIndexHtml(indexPath);
    return serveShellHtml(doc, HTML_CACHE_CONTROL);
  });
}
