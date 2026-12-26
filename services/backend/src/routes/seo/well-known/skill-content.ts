/**
 * Skill bodies served at `/.well-known/agent-skills/<slug>/SKILL.md`.
 *
 * Strictly read-only catalog surface:
 *   - `localpulse-overview` — discovery overview (catalog feeds, MCP, read-only CLI).
 *   - `browse-events`       — query events via MCP `localpulse.cities.list`,
 *                             `localpulse.events.list`, `localpulse.events.get_detail`.
 */

import { CLI_VERSION, EXIT_CODES } from "@localpulse/cli/docs";
import {
  CARD_PREVIEWS_CAP,
  EVENTS_LIST_LIMIT,
  EVENTS_LIST_TIME_INTENT_VALUES,
  MEDIA_PREVIEWS_CAP,
  TOOL_CITIES_LIST,
  TOOL_EVENTS_LIST,
  TOOL_EVENT_DETAIL,
} from "@localpulse/api-contracts";

import { toAbsoluteTemplateUrl, toAbsoluteUrl } from "../../../services/seo/url";

export interface SkillBodies {
  readonly overview: string;
  readonly browse: string;
}

type AbsoluteUrl = (path: string) => string;

export function buildSkillBodies(siteUrl: string): SkillBodies {
  const abs: AbsoluteUrl = (path) => toAbsoluteUrl(path, siteUrl);
  const absTpl: AbsoluteUrl = (path) => toAbsoluteTemplateUrl(path, siteUrl);
  return {
    overview: buildOverviewSkill(siteUrl, abs, absTpl),
    browse: buildBrowseSkill(siteUrl, abs, absTpl),
  };
}

function buildOverviewSkill(
  siteUrl: string,
  abs: AbsoluteUrl,
  absTpl: AbsoluteUrl,
): string {
  const exitCodeLines = EXIT_CODES.map((c) => `- \`${c.code}\` ${c.meaning}`).join("\n");
  return `# Skill: Local Pulse — discovery overview

Local Pulse is a direct, structured local-events data catalog for the Netherlands.
All public surfaces are **read-only** and require **no authentication**:

- **Catalog JSON & iCalendar feeds** — \`GET ${abs("/catalog.json")}\`,
  \`GET ${absTpl("/{city}.json")}\`, \`GET ${absTpl("/{city}.ics")}\`.
- **MCP (Streamable HTTP)** — \`POST ${abs("/mcp")}\` with
  \`${TOOL_CITIES_LIST}\`, \`${TOOL_EVENTS_LIST}\`, and \`${TOOL_EVENT_DETAIL}\`.
- **REST API** — \`GET ${abs("/api/events")}\` and \`GET ${abs("/api/events/<poster_id>")}\`.
- **Public CLI** — \`bunx @localpulse/cli@${CLI_VERSION}\` (\`cities\`, \`events list\`, \`events show\`, \`config\`).

The site itself (\`${siteUrl}\`) is a SolidJS SPA. Use the structured feeds,
MCP endpoint, or REST API instead of scraping HTML.

## Single-fetch entry point

\`GET ${abs("/.well-known/localpulse/index.json")}\` — the capability manifest.
Also advertised on \`GET /\` via the RFC 8288 \`Link\` header (\`rel="agent-manifest"\`).

## Skill catalog

- \`browse-events\` — list cities and structured events over MCP at
  \`${abs("/mcp")}\`. Read-only, up to ${EVENTS_LIST_LIMIT.MAX} events per call. See
  \`${abs("/.well-known/agent-skills/browse-events/SKILL.md")}\`.

## CLI quick reference (v${CLI_VERSION})

- \`localpulse cities [--json] [--quiet]\`
- \`localpulse events list [--city <city>] [--kind <type>] [--free] [--date-from <iso>] [--date-to <iso>] [--limit <n>] [--offset <n>] [--json] [--quiet]\`
- \`localpulse events show <poster_id> [--json]\`
- \`localpulse config [set api-url <url> | reset]\`

Exit codes:
${exitCodeLines}

## Versions

- CLI: \`${CLI_VERSION}\`. Pinned in the manifest under \`cli.version\`.
- MCP protocol / server: see \`${abs("/.well-known/mcp/server-card.json")}\`.
`;
}

function buildBrowseSkill(
  siteUrl: string,
  abs: AbsoluteUrl,
  absTpl: AbsoluteUrl,
): string {
  const intentList = EVENTS_LIST_TIME_INTENT_VALUES.map((v) => `\`${v}\``).join(" \\| ");
  return `# Skill: Browse Local Pulse events

List cities and structured upcoming events from the Local Pulse data catalog
over MCP or direct JSON/ICS feeds. **Read-only, no authentication required.**

## Endpoint

\`POST ${abs("/mcp")}\` — JSON-RPC 2.0 over Streamable HTTP.

- Required headers: \`Content-Type: application/json\`,
  \`Accept: application/json, text/event-stream\`.
- Stateless: send \`initialize\`, \`notifications/initialized\`, then \`tools/call\`.

## Tools

1. \`${TOOL_CITIES_LIST}\` — list all cities with venue counts, upcoming counts, and \`json_url\` / \`ics_url\`.
2. \`${TOOL_EVENTS_LIST}\` — structured event listing with filters and SQL offset pagination.
3. \`${TOOL_EVENT_DETAIL}\` — full sectioned detail for one \`poster_id\`.

Retrieve authoritative JSON Schemas via \`tools/list\` or
\`${abs("/.well-known/mcp/server-card.json")}\`.

## \`${TOOL_EVENTS_LIST}\` input

| Field | Type | Notes |
|---|---|---|
| \`city\` | string | Optional city name or slug (e.g. \`amsterdam\`). |
| \`date_from\` | string | Optional ISO-8601 date or datetime lower bound. |
| \`date_to\` | string | Optional ISO-8601 date or datetime upper bound. |
| \`time_intent\` | enum | Optional: ${intentList}. |
| \`timezone\` | string | Optional IANA timezone (**requires \`time_intent\`**). |
| \`kind\` | string | Optional \`event_type\` filter (e.g. \`concert\`, \`club\`). |
| \`free\` | boolean | Optional; \`true\` filters to free events. |
| \`limit\` | number | ${EVENTS_LIST_LIMIT.MIN}–${EVENTS_LIST_LIMIT.MAX} (default ${EVENTS_LIST_LIMIT.DEFAULT}). |
| \`offset\` | number | SQL offset \`>= 0\` (default 0, unbounded). Pass \`next_offset\` to continue. |

## Response (\`structuredContent\`)

\`\`\`json
{
  "results": [
    {
      "poster_id": "string",
      "title": "string",
      "event_datetime": "ISO 8601, YYYY-MM-DD when start_time_unknown, or null",
      "start_time_unknown": false,
      "venue_name": "string or null",
      "venue_city": "string or null",
      "tags": ["string"],
      "pricing": { "free": false, "amount": 18, "min": null, "max": null, "currency": "EUR", "price_unknown": false },
      "ticketing_url": "https://shop.example.com/... or null",
      "previews": ["https://artistx.bandcamp.com/..."],
      "has_more_previews": false,
      "frontend_url": "https://${urlHost(siteUrl)}/events/<city>/e/<slug>--<id>/"
    }
  ],
  "offset": 0,
  "limit": 50,
  "next_offset": 50
}
\`\`\`

\`previews\` on list cards is capped at ${CARD_PREVIEWS_CAP}; call
\`${TOOL_EVENT_DETAIL}\` with \`sections=["media"]\` for up to
${MEDIA_PREVIEWS_CAP} preview URLs.

## Direct feeds (no MCP needed)

- \`GET ${abs("/catalog.json")}\` — city index with today / tomorrow / next-week / upcoming counts
- \`GET ${absTpl("/{city}.json")}\` — full upcoming event list for a city
- \`GET ${absTpl("/{city}.ics")}\` — RFC 5545 iCalendar feed for a city

## See also

- Capability manifest: \`${abs("/.well-known/localpulse/index.json")}\`
- MCP server card: \`${abs("/.well-known/mcp/server-card.json")}\`
- API catalog: \`${abs("/.well-known/api-catalog")}\`
`;
}

function urlHost(siteUrl: string): string {
  try {
    return new URL(siteUrl).host;
  } catch {
    return siteUrl.replace(/^https?:\/\//, "").replace(/\/$/, "");
  }
}
