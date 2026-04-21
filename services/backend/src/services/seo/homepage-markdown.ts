/**
 * Terse markdown homepage served when an agent content-negotiates
 * `Accept: text/markdown` on `GET /`. Kept in lock-step with
 * `HOMEPAGE_LINK_HEADER` in `routes/seo/spa.ts` — every rel there has a
 * prose anchor here — plus a pointer to the capability manifest, which is
 * the single-fetch source of truth for machine-readable surfaces.
 *
 * Memoized per siteUrl: the body is pure of any request state, siteUrl is
 * effectively immutable at runtime, and the hot path is hit once per
 * agent visit.
 */

import { toAbsoluteUrl } from "./url";

const cache = new Map<string, string>();

function render(siteUrl: string): string {
  const abs = (path: string): string => toAbsoluteUrl(path, siteUrl);
  // URI-template links (RFC 6570) must keep literal `{var}` braces.
  // `toAbsoluteUrl` uses `new URL(...)` which percent-encodes braces to
  // `%7B`/`%7D`, which breaks template substitution on the client.
  const siteRoot = siteUrl.replace(/\/+$/, "");
  const absTemplate = (pathTemplate: string): string =>
    `${siteRoot}${pathTemplate.startsWith("/") ? "" : "/"}${pathTemplate}`;
  return `# Local Pulse

Event-poster discovery platform for the Netherlands. Read events via MCP;
write events via the \`localpulse\` CLI.

## Machine-readable surfaces

- Capability manifest (single-fetch entry point): ${abs("/.well-known/localpulse/index.json")}
- MCP JSON-RPC endpoint (read-only, no auth): ${abs("/mcp")}
- MCP server card: ${abs("/.well-known/mcp/server-card.json")}
- Agent skills index: ${abs("/.well-known/agent-skills/index.json")}
- API catalog (RFC 9727): ${abs("/.well-known/api-catalog")}
- Events JSON listing: ${abs("/api/events")}
- Sitemap: ${abs("/sitemap.xml")}
- Editorial charter: ${abs("/.well-known/localpulse/charter.md")}

## Event pages

Canonical event URLs are content-negotiated and also reachable via
\`.md\` / \`.json\` siblings:

- \`${absTemplate("/events/{city}/e/{slug}")}\` (HTML default)
- \`${absTemplate("/events/{city}/e/{slug}.json")}\` — EventPageDocument JSON
- \`${absTemplate("/events/{city}/e/{slug}.md")}\` — terse GFM markdown

Fetch the capability manifest for the full list of surfaces plus CLI
install and authentication metadata.
`;
}

export function buildHomepageMarkdown(siteUrl: string): string {
  const cached = cache.get(siteUrl);
  if (cached !== undefined) return cached;
  const body = render(siteUrl);
  cache.set(siteUrl, body);
  return body;
}
