/**
 * Canonical event page routes.
 *
 * Ports `seo_routes.py:seo_event_detail_with[out]_city`. Renders the
 * SPA shell with event-specific `<title>`, `<meta>`, OG, Twitter, and
 * JSON-LD tags stitched in before `</head>`. Trailing-slash variants
 * are mounted explicitly to match FastAPI; the global trailing-slash
 * middleware would 301 them to the bare path, but Python's behavior
 * is to accept both and 308-redirect to the canonical path (with or
 * without city) when the requested URL doesn't match.
 */

import type { Context, Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { SEO_CACHE_CONTROL } from "../../config/constants";
import { getSettings } from "../../config/env";
import { getPool } from "../../db/pool";
import { loadEventDetailBySlug } from "../../services/seo/event-lookup";
import { escapeHtml, escapeHtmlAttribute } from "../../services/seo/html-escape";
import {
  insertBeforeHeadClose,
  readFrontendIndexHtml,
  resolveFrontendIndexPath,
  stripBaselineSeoTags,
} from "../../services/seo/html-shell";
import {
  buildEventPageMetadata,
  escapeJsonLdForScriptTag,
  type EventPageMetadata,
} from "../../services/seo/metadata";

const SITE_NAME = "Local Pulse";
const TITLE_TAG_RE = /<title>.*?<\/title>/is;
const META_DESCRIPTION_TAG_RE =
  /<meta\s+name=["']description["']\s+content=["'][^"']*["']\s*\/?>/i;
const BASELINE_OG_COMMENT_RE =
  /<!--\s*Baseline\s+OG\s*\/\s*Twitter\s+tags\b[^>]*-->/i;

const EVENT_NOT_FOUND_HTML =
  "<!DOCTYPE html><html><head><title>Event Not Found</title></head>" +
  "<body><h1>404 - Event Not Found</h1>" +
  "<p>The event you're looking for doesn't exist or has been removed.</p>" +
  "<a href='/'>Back to homepage</a></body></html>";

const EXPIRED_EVENT_GRACE_DAYS = 7;

function normalizeRequestPath(path: string): string {
  return path !== "/" && path.endsWith("/") ? path.slice(0, -1) : path;
}

function replaceOrInsert(
  document: string,
  pattern: RegExp,
  replacement: string,
): string {
  if (pattern.test(document)) {
    return document.replace(pattern, replacement);
  }
  return insertBeforeHeadClose(document, replacement);
}

function buildHeadSnippet(metadata: EventPageMetadata, noindex: boolean): string {
  const titleEscaped = escapeHtmlAttribute(metadata.title);
  const descriptionEscaped = escapeHtmlAttribute(metadata.description);
  const canonicalEscaped = escapeHtmlAttribute(metadata.canonical_url);
  const imageAltEscaped = escapeHtmlAttribute(metadata.image_alt);
  const imageUrlEscaped = metadata.image_url
    ? escapeHtmlAttribute(metadata.image_url)
    : null;

  const tags: string[] = [];
  if (noindex) {
    tags.push('<meta name="robots" content="noindex, nofollow" />');
  }
  tags.push(`<link rel="canonical" href="${canonicalEscaped}" />`);
  tags.push('<meta property="og:type" content="event" />');
  tags.push(`<meta property="og:title" content="${titleEscaped}" />`);
  tags.push(`<meta property="og:description" content="${descriptionEscaped}" />`);
  tags.push(`<meta property="og:url" content="${canonicalEscaped}" />`);
  tags.push(
    `<meta property="og:site_name" content="${escapeHtmlAttribute(SITE_NAME)}" />`,
  );
  tags.push(`<meta name="twitter:title" content="${titleEscaped}" />`);
  tags.push(`<meta name="twitter:description" content="${descriptionEscaped}" />`);

  if (imageUrlEscaped) {
    tags.push('<meta name="twitter:card" content="summary_large_image" />');
    tags.push(`<meta property="og:image" content="${imageUrlEscaped}" />`);
    tags.push(`<meta property="og:image:alt" content="${imageAltEscaped}" />`);
    if (metadata.image_width && metadata.image_height) {
      tags.push(
        `<meta property="og:image:width" content="${Math.trunc(metadata.image_width)}" />`,
      );
      tags.push(
        `<meta property="og:image:height" content="${Math.trunc(metadata.image_height)}" />`,
      );
    }
    tags.push(`<meta name="twitter:image" content="${imageUrlEscaped}" />`);
    tags.push(`<meta name="twitter:image:alt" content="${imageAltEscaped}" />`);
  } else {
    tags.push('<meta name="twitter:card" content="summary" />');
  }

  if (typeof metadata.json_ld === "string") {
    const escapedJsonLd = escapeJsonLdForScriptTag(metadata.json_ld);
    tags.push(`<script type="application/ld+json">${escapedJsonLd}</script>`);
  }

  return tags.join("\n");
}

export function renderEventPageHtml(
  metadata: EventPageMetadata,
  options: { distDir: string; noindex: boolean },
): string {
  const indexPath = resolveFrontendIndexPath(options.distDir);
  let doc = readFrontendIndexHtml(indexPath);
  doc = stripBaselineSeoTags(doc);
  doc = replaceOrInsert(
    doc,
    TITLE_TAG_RE,
    `<title>${escapeHtml(metadata.title)} | Local Pulse</title>`,
  );
  doc = replaceOrInsert(
    doc,
    META_DESCRIPTION_TAG_RE,
    `<meta name="description" content="${escapeHtmlAttribute(metadata.description)}" />`,
  );

  const snippet = buildHeadSnippet(metadata, options.noindex);
  if (BASELINE_OG_COMMENT_RE.test(doc)) {
    return doc.replace(BASELINE_OG_COMMENT_RE, snippet);
  }
  return insertBeforeHeadClose(doc, snippet);
}

function parseIsoToDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const hasOffset = /[zZ]$|[+-]\d\d:\d\d$/.test(value);
  const iso = hasOffset ? value : `${value}Z`;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

function isEventExpired(detail: {
  event: { event_datetime: string | null; event_datetimes: string[] | null };
}): boolean {
  const candidates: Date[] = [];
  const primary = parseIsoToDate(detail.event.event_datetime);
  if (primary !== null) candidates.push(primary);
  for (const raw of detail.event.event_datetimes ?? []) {
    const d = parseIsoToDate(raw);
    if (d !== null) candidates.push(d);
  }
  if (candidates.length === 0) return false;
  const latest = candidates.reduce((a, b) => (a.getTime() >= b.getTime() ? a : b));
  const graceCutoff = new Date(
    Date.now() - EXPIRED_EVENT_GRACE_DAYS * 24 * 60 * 60 * 1000,
  );
  return latest.getTime() < graceCutoff.getTime();
}

async function renderEventDetailResponse(
  c: Context<AppEnv>,
  args: { citySlug: string | null; eventSlug: string },
): Promise<Response> {
  const settings = getSettings();
  const sql = getPool();
  const detail = await loadEventDetailBySlug({
    sql,
    citySlug: args.citySlug,
    eventSlug: args.eventSlug,
  });
  if (!detail) {
    return new Response(EVENT_NOT_FOUND_HTML, {
      status: 404,
      headers: { "Content-Type": "text/html; charset=utf-8" },
    });
  }

  const metadata = buildEventPageMetadata(detail);
  const canonicalPath = metadata.canonical_path;
  const requestPath = new URL(c.req.url).pathname;
  if (normalizeRequestPath(requestPath) !== normalizeRequestPath(canonicalPath)) {
    return c.redirect(canonicalPath, 308);
  }

  const expired = isEventExpired(detail);
  const html = renderEventPageHtml(metadata, {
    distDir: settings.services.frontendDistDir,
    noindex: expired,
  });
  return new Response(html, {
    status: 200,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": SEO_CACHE_CONTROL,
    },
  });
}

export function registerEventSeoRoutes(app: Hono<AppEnv>): void {
  app.get("/events/e/:event_slug", (c) =>
    renderEventDetailResponse(c, {
      citySlug: null,
      eventSlug: c.req.param("event_slug"),
    }),
  );
  app.get("/events/:city_slug/e/:event_slug", (c) =>
    renderEventDetailResponse(c, {
      citySlug: c.req.param("city_slug"),
      eventSlug: c.req.param("event_slug"),
    }),
  );
}
