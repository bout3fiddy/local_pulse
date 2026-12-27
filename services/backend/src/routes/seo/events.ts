/**
 * Canonical event page routes.
 *
 * Renders HTML, JSON, or Markdown representations of a single event
 * keyed on its canonical slug. HTML is the default; clients can reach the
 * alternates by sending `Accept: application/json` / `Accept: text/markdown`
 * or by appending a `.json` / `.md` extension to the canonical URL.
 *
 * Trailing-slash variants are mounted explicitly; the global trailing-slash
 * middleware would 301 them to the bare path, but the handler 308-redirects
 * to the canonical path (with or without city, with the requested
 * representation suffix) when the requested URL doesn't match.
 */

import { existsSync } from "node:fs";

import type { Context, Hono } from "hono";

import { isRun, type EventDetail } from "@localpulse/api-contracts";

import type { AppEnv } from "../../app/createApp";
import { SEO_CACHE_CONTROL } from "../../config/constants";
import { getSettings } from "../../config/env";
import { getPool } from "../../db/pool";
import { pickRepresentation } from "../../shared/http/accept";
import { buildLinkHeader } from "../../shared/http/link-header";
import {
  MEDIA_TYPE_HTML,
  MEDIA_TYPE_JSON,
  MEDIA_TYPE_MARKDOWN_GFM,
} from "../../shared/http/media-types";
import { parseIsoToDate } from "../../shared/time-utils";
import { loadEventDetailBySlug } from "../../services/seo/event-lookup";
import {
  buildEventJsonBody,
  buildEventMarkdownBody,
  buildEventPageDocument,
} from "../../services/seo/event-representations";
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

const EVENT_NOT_FOUND_JSON = JSON.stringify({
  error: "not_found",
  detail: "Event not found",
});

const EVENT_NOT_FOUND_MARKDOWN =
  "# Event not found\n\nThe event you're looking for doesn't exist or has been removed.\n";

const EXPIRED_EVENT_GRACE_DAYS = 7;

type Representation = "html" | "json" | "markdown";

interface RepresentationSpec {
  readonly mediaType: string;
  readonly extension: "" | ".json" | ".md";
  readonly notFoundBody: string;
}

const REPRESENTATIONS: Record<Representation, RepresentationSpec> = {
  html: {
    mediaType: MEDIA_TYPE_HTML,
    extension: "",
    notFoundBody: EVENT_NOT_FOUND_HTML,
  },
  json: {
    mediaType: MEDIA_TYPE_JSON,
    extension: ".json",
    notFoundBody: EVENT_NOT_FOUND_JSON,
  },
  markdown: {
    mediaType: MEDIA_TYPE_MARKDOWN_GFM,
    extension: ".md",
    notFoundBody: EVENT_NOT_FOUND_MARKDOWN,
  },
};

const OFFERED_MEDIA_TYPES: readonly string[] = [
  REPRESENTATIONS.html.mediaType,
  REPRESENTATIONS.json.mediaType,
  REPRESENTATIONS.markdown.mediaType,
];

function representationFromMediaType(
  mediaType: string | null,
): Representation {
  if (mediaType === REPRESENTATIONS.json.mediaType) return "json";
  if (mediaType === REPRESENTATIONS.markdown.mediaType) return "markdown";
  return "html";
}

function normalizeRequestPath(path: string): string {
  return path !== "/" && path.endsWith("/") ? path.slice(0, -1) : path;
}

function buildAlternateLinkHeader(canonicalPathNoSlash: string): string {
  // Use the canonical media-type constants so Content-Type on the wire,
  // the offered-set in Accept negotiation, and the Link `type` never drift.
  return buildLinkHeader([
    {
      href: `${canonicalPathNoSlash}.md`,
      rel: "alternate",
      type: MEDIA_TYPE_MARKDOWN_GFM,
    },
    {
      href: `${canonicalPathNoSlash}.json`,
      rel: "alternate",
      type: MEDIA_TYPE_JSON,
    },
  ]);
}

function splitSlugExtension(
  rawSlug: string,
): { eventSlug: string; forced: Representation | null } {
  if (rawSlug.endsWith(".md")) {
    return { eventSlug: rawSlug.slice(0, -3), forced: "markdown" };
  }
  if (rawSlug.endsWith(".json")) {
    return { eventSlug: rawSlug.slice(0, -5), forced: "json" };
  }
  return { eventSlug: rawSlug, forced: null };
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

export function renderEventNotFoundHtml(distDir: string): string {
  const indexPath = resolveFrontendIndexPath(distDir);
  if (!existsSync(indexPath)) {
    return EVENT_NOT_FOUND_HTML;
  }
  let doc = readFrontendIndexHtml(indexPath);
  doc = stripBaselineSeoTags(doc);
  doc = replaceOrInsert(
    doc,
    TITLE_TAG_RE,
    "<title>Event not found | Local Pulse</title>",
  );
  return insertBeforeHeadClose(doc, '<meta name="robots" content="noindex">');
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

function isEventExpired(detail: EventDetail): boolean {
  const candidates: Date[] = [];
  const primary = parseIsoToDate(detail.event.event_datetime);
  if (primary !== null) candidates.push(primary);
  const runEnds = (detail.event.event_datetime_ranges ?? []).filter(isRun).map((run) => run.stop);
  for (const raw of [...(detail.event.event_datetimes ?? []), ...runEnds]) {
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
  args: { citySlug: string | null; rawSlug: string },
): Promise<Response> {
  const { eventSlug, forced } = splitSlugExtension(args.rawSlug);

  const representation: Representation =
    forced ??
    representationFromMediaType(
      pickRepresentation(c.req.header("accept") ?? null, OFFERED_MEDIA_TYPES),
    );
  const spec = REPRESENTATIONS[representation];

  const settings = getSettings();
  const sql = getPool();
  const detail = await loadEventDetailBySlug({
    sql,
    citySlug: args.citySlug,
    eventSlug,
  });

  if (!detail) {
    const body =
      representation === "html"
        ? renderEventNotFoundHtml(settings.services.frontendDistDir)
        : spec.notFoundBody;
    // 404 body was chosen by Accept negotiation, so intermediaries must not
    // cross-serve a JSON/Markdown miss to an HTML requester on the same URL.
    return new Response(body, {
      status: 404,
      headers: { "Content-Type": spec.mediaType, Vary: "Accept" },
    });
  }

  const metadata = buildEventPageMetadata(detail);
  const canonicalPathNoSlash = normalizeRequestPath(metadata.canonical_path);
  // The redirect check pins the URL-shape to what the client asked for:
  // sibling URLs keep their extension; the HTML canonical has no
  // extension and may serve any negotiated representation.
  const requestedExtension = forced ? REPRESENTATIONS[forced].extension : "";
  const requestPath = new URL(c.req.url).pathname;
  const expectedPathNoSlash = canonicalPathNoSlash + requestedExtension;
  if (normalizeRequestPath(requestPath) !== expectedPathNoSlash) {
    return c.redirect(expectedPathNoSlash, 308);
  }

  const expired = isEventExpired(detail);
  const alternateLink = buildAlternateLinkHeader(canonicalPathNoSlash);
  const baseHeaders: Record<string, string> = {
    "Content-Type": spec.mediaType,
    "Cache-Control": SEO_CACHE_CONTROL,
    Vary: "Accept",
    Link: alternateLink,
  };

  if (representation === "html") {
    const html = renderEventPageHtml(metadata, {
      distDir: settings.services.frontendDistDir,
      noindex: expired,
    });
    return new Response(html, { status: 200, headers: baseHeaders });
  }

  const doc = buildEventPageDocument(detail, metadata);
  const body =
    representation === "json"
      ? buildEventJsonBody(doc)
      : buildEventMarkdownBody(doc);
  const headers: Record<string, string> = { ...baseHeaders };
  if (expired) headers["X-Robots-Tag"] = "noindex, nofollow";
  return new Response(body, { status: 200, headers });
}

export function registerEventSeoRoutes(app: Hono<AppEnv>): void {
  app.get("/events/e/:event_slug", (c) =>
    renderEventDetailResponse(c, {
      citySlug: null,
      rawSlug: c.req.param("event_slug"),
    }),
  );
  app.get("/events/:city_slug/e/:event_slug", (c) =>
    renderEventDetailResponse(c, {
      citySlug: c.req.param("city_slug"),
      rawSlug: c.req.param("event_slug"),
    }),
  );
}
