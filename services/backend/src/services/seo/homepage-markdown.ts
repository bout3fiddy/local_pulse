/**
 * Terse markdown homepage served when an agent content-negotiates
 * `Accept: text/markdown` on `GET /`.
 */

import { toAbsoluteTemplateUrl, toAbsoluteUrl } from "./url";

const cache = new Map<string, string>();

function render(siteUrl: string): string {
  const abs = (path: string): string => toAbsoluteUrl(path, siteUrl);
  const absTemplate = (t: string): string => toAbsoluteTemplateUrl(t, siteUrl);
  return `# Local Pulse

Read-only structured local-events data catalog for the Netherlands.
Consume direct city JSON/iCalendar feeds, MCP tools, REST endpoints, or the
read-only \`localpulse\` CLI — no authentication required.

## How to query

- For genre, artist, venue, or vibe queries, fetch the edge-cached city JSON feed (\`${absTemplate("/{city}.json")}\`) or paginate \`localpulse.events.list\` by \`city\` + \`date_from\`/\`date_to\` (50–100/page) and filter locally.
- Do **not** pass genres or keywords in \`kind\` — \`kind\` only matches broad event types (e.g. \`concert\`, \`exhibition\`, \`club\`, \`workshop\`).

## Machine-readable surfaces

- LLM / agent guide: ${abs("/llms.txt")}
- Capability manifest (single-fetch entry point): ${abs("/.well-known/localpulse/index.json")}
- City catalog directory: ${abs("/catalog.json")}
- Per-city JSON feed: \`${absTemplate("/{city}.json")}\`
- Per-city iCalendar feed: \`${absTemplate("/{city}.ics")}\`
- MCP JSON-RPC endpoint (read-only, no auth): ${abs("/mcp")}
- MCP server card: ${abs("/.well-known/mcp/server-card.json")}
- Agent skills index: ${abs("/.well-known/agent-skills/index.json")}
- API catalog (RFC 9727): ${abs("/.well-known/api-catalog")}
- Events REST listing: ${abs("/api/events")}
- Sitemap: ${abs("/sitemap.xml")}

## Event pages

Canonical event URLs are content-negotiated and also reachable via
\`.md\` / \`.json\` siblings:

- \`${absTemplate("/events/{city}/e/{slug}")}\` (HTML default)
- \`${absTemplate("/events/{city}/e/{slug}.json")}\` — EventPageDocument JSON
- \`${absTemplate("/events/{city}/e/{slug}.md")}\` — terse GFM markdown
`;
}

export function buildHomepageMarkdown(siteUrl: string): string {
  const cached = cache.get(siteUrl);
  if (cached !== undefined) return cached;
  const body = render(siteUrl);
  cache.set(siteUrl, body);
  return body;
}
