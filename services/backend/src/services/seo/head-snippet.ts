/**
 * Homepage head-snippet + LCP preload tag builders.
 *
 * Both emit plain template strings so the SPA shell can inject them verbatim
 * before `</head>` without framework escaping differences.
 */

import { LCP_DERIVATIVE_WIDTHS, LCP_IMAGE_SIZES } from "@localpulse/api-contracts";

import { escapeHtmlAttribute } from "./html-escape";
import { escapeJsonLdForScriptTag } from "./metadata";

/** Return `scheme://authority` for a URL, or null when unparsable. */
export function originFromUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    if (!parsed.protocol || !parsed.hostname) return null;
    return `${parsed.protocol}//${parsed.host}`;
  } catch {
    return null;
  }
}

/** Responsive `<link rel="preload">` for the LCP poster image. */
export function buildLcpPreloadTag(posterUrl: string): string {
  try {
    const parsed = new URL(posterUrl);
    // Split path into parent directory + filename stem.
    const pathname = parsed.pathname;
    const lastSlash = pathname.lastIndexOf("/");
    const parent = lastSlash === -1 ? "" : pathname.slice(0, lastSlash);
    const fileName = lastSlash === -1 ? pathname : pathname.slice(lastSlash + 1);
    const dotIndex = fileName.lastIndexOf(".");
    const stem = dotIndex === -1 ? fileName : fileName.slice(0, dotIndex);
    const origin = `${parsed.protocol}//${parsed.host}`;

    const srcsetParts: string[] = [];
    for (const w of LCP_DERIVATIVE_WIDTHS) {
      srcsetParts.push(`${origin}${parent}/derivatives/${w}/${stem}.webp ${w}w`);
    }
    const imagesrcset = escapeHtmlAttribute(srcsetParts.join(", "));
    const imagesizes = escapeHtmlAttribute(LCP_IMAGE_SIZES);
    return (
      `<link rel="preload" as="image" ` +
      `imagesrcset="${imagesrcset}" ` +
      `imagesizes="${imagesizes}" ` +
      `fetchpriority="high" />`
    );
  } catch {
    const escaped = escapeHtmlAttribute(posterUrl);
    return `<link rel="preload" as="image" href="${escaped}" fetchpriority="high" />`;
  }
}

export interface HomepageHeadSnippetOptions {
  siteUrl: string;
  hankoApiUrl: string | null;
  lcpPreloadTag?: string | null;
}

/**
 * Build the homepage `<head>` snippet: canonical link, OG/Twitter,
 * WebSite JSON-LD, optional LCP preload, optional Hanko preconnect.
 * Returns the tags joined by newlines (no trailing newline).
 */
export function buildHomepageHeadSnippet(options: HomepageHeadSnippetOptions): string {
  const baseUrl = options.siteUrl.replace(/\/+$/, "");
  const homepageUrl = baseUrl + "/";
  const escapedHomepage = escapeHtmlAttribute(homepageUrl);
  const escapedBase = escapeHtmlAttribute(baseUrl);
  const websiteJsonLd = JSON.stringify({
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: "Local Pulse",
    url: homepageUrl,
    description: "Discover local events, concerts, and cultural happenings",
    potentialAction: {
      "@type": "SearchAction",
      target: `${homepageUrl}?q={search_term_string}`,
      "query-input": "required name=search_term_string",
    },
  });
  const escapedWebsiteJsonLd = escapeJsonLdForScriptTag(websiteJsonLd);

  const tags: string[] = [
    `<link rel="canonical" href="${escapedHomepage}" />`,
    `<link rel="alternate" type="text/plain" href="${escapedBase}/llms.txt" title="LLM and agent guide" />`,
    `<link rel="alternate" type="text/markdown" href="${escapedHomepage}" title="Markdown homepage" />`,
    `<link rel="agent-manifest" type="application/json" href="${escapedBase}/.well-known/localpulse/index.json" />`,
    `<link rel="mcp-server-card" type="application/json" href="${escapedBase}/.well-known/mcp/server-card.json" />`,
    `<link rel="api-catalog" type="application/linkset+json" href="${escapedBase}/.well-known/api-catalog" />`,
    `<link rel="agent-skills" type="application/json" href="${escapedBase}/.well-known/agent-skills/index.json" />`,
    `<link rel="mcp" href="${escapedBase}/mcp" />`,
    '<meta property="og:type" content="website" />',
    '<meta property="og:site_name" content="Local Pulse" />',
    '<meta property="og:title" content="Local Pulse — Discover Local Events" />',
    '<meta property="og:description" content="Discover local events, concerts, and cultural happenings" />',
    `<meta property="og:url" content="${escapedHomepage}" />`,
    '<meta name="twitter:card" content="summary" />',
    '<meta name="twitter:title" content="Local Pulse — Discover Local Events" />',
    '<meta name="twitter:description" content="Discover local events, concerts, and cultural happenings" />',
    `<script type="application/ld+json">${escapedWebsiteJsonLd}</script>`,
  ];

  if (options.lcpPreloadTag) {
    tags.unshift(options.lcpPreloadTag);
  }

  const hankoOrigin = originFromUrl(options.hankoApiUrl);
  if (hankoOrigin) {
    const escapedOrigin = escapeHtmlAttribute(hankoOrigin);
    tags.unshift(
      `<link rel="preconnect" href="${escapedOrigin}" crossorigin="use-credentials" />`,
    );
  }

  return tags.join("\n");
}
