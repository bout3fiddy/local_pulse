/**
 * Skill bodies served at `/.well-known/agent-skills/<slug>/SKILL.md`.
 *
 * Generated from constants the same code paths use at runtime — wire-contract
 * field names, MCP tool ids, exit codes, audit categories, embed allowlists,
 * CLI version, capability-manifest URLs — so an external agent that pins by
 * digest gets bodies that cannot drift from the live contracts.
 *
 * Three skills are produced:
 *   - `search-events`   — read events via MCP `localpulse.search.events`.
 *   - `publish-draft`   — write events via the `localpulse` CLI.
 *   - `localpulse-overview` — single-screen "what does Local Pulse offer".
 *
 * `agent-skills.ts` consumes `buildSkillBodies(siteUrl)` once at module load
 * and feeds each body to `defineSkill()`, which sha256-digests it for the
 * agent-skills index.
 */

import {
  AUDIT_CHECKS,
  AUDIT_JSON_NOTE,
  CLI_VERSION,
  EXIT_CODES,
} from "@localpulse/cli/docs";
import {
  CARD_PREVIEWS_CAP,
  DEVICE_CODE,
  DEVICE_CODE_PATHS,
  EMBED_PLATFORMS,
  MAX_DATETIME_RANGES,
  MAX_DESCRIPTION_LENGTH,
  MAX_DESCRIPTION_PARAGRAPH_COUNT,
  MAX_EMBED_URLS,
  MAX_PERFORMERS_COUNT,
  MAX_TAGS,
  MAX_TITLE_LENGTH,
  MAX_VENUE_NAME_LENGTH,
  MEDIA_PREVIEWS_CAP,
  SEARCH_CURSOR,
  SEARCH_LIMIT,
  SEARCH_TIME_INTENT_VALUES,
  TOOL_SEARCH_EVENTS,
} from "@localpulse/api-contracts";

import { toAbsoluteUrl } from "../../../services/seo/url";

export interface SkillBodies {
  readonly overview: string;
  readonly search: string;
  readonly publish: string;
}

type AbsoluteUrl = (path: string) => string;

export function buildSkillBodies(siteUrl: string): SkillBodies {
  const abs: AbsoluteUrl = (path) => toAbsoluteUrl(path, siteUrl);
  return {
    overview: buildOverviewSkill(siteUrl, abs),
    search: buildSearchSkill(siteUrl, abs),
    publish: buildPublishSkill(abs),
  };
}

// ---------------------------------------------------------------------------
// Overview skill
// ---------------------------------------------------------------------------

function buildOverviewSkill(siteUrl: string, abs: AbsoluteUrl): string {
  return `# Skill: Local Pulse — discovery overview

Local Pulse is an event-poster discovery platform for the Netherlands. Agents
can do two things:

- **Read** public events via MCP (no auth required).
- **Write** event drafts via the \`localpulse\` CLI (auth required; token
  minted interactively in a browser).

The site itself (\`${siteUrl}\`) is a SolidJS SPA and is **not**
machine-readable beyond the structured surfaces below — fetching \`/dev\` from
an HTTP agent returns an empty shell.

## When to use

When a user asks "what can I do with Local Pulse" or you need to plan which
endpoint to hit before invoking a more specific skill.

## Single-fetch entry point

\`GET ${abs("/.well-known/localpulse/index.json")}\` — the capability manifest.
Lists every machine-readable surface (skills, MCP card, api-catalog, JSON
schema for the publish payload, audit checks, charter, a worked event
example, sitemap, health) plus CLI install + auth metadata.

The same manifest URL is also advertised on \`GET /\` via the RFC 8288
\`Link\` header (\`rel="agent-manifest"\`). One \`GET /\` is enough to start
discovery.

## Skill catalog

- \`search-events\` — call \`${TOOL_SEARCH_EVENTS}\` over MCP at
  \`${abs("/mcp")}\`. Read-only. See
  \`${abs("/.well-known/agent-skills/search-events/SKILL.md")}\`.
- \`publish-draft\` — create + publish event drafts via the \`localpulse\`
  CLI. Writes; requires a human-minted token. See
  \`${abs("/.well-known/agent-skills/publish-draft/SKILL.md")}\`.

## Versions

- CLI: \`${CLI_VERSION}\`. Pinned in the manifest under \`cli.version\`.
- MCP protocol / server: see \`${abs("/.well-known/mcp/server-card.json")}\`.

## What NOT to do

- Do not parse \`${siteUrl}/dev\` as if it were content — it is a JS-only
  SPA. Use the structured surfaces in the manifest instead.
- Do not invent CLI tokens. There is no programmatic provisioning, but
  the CLI's \`--device\` flag (RFC 8628 device-code grant) lets the agent
  initiate a pairing; the human approves it once in a browser. The minted
  \`lp_cli_*\` token is delivered straight to the polling CLI; the operator
  never types a secret. See the \`publish-draft\` skill body for details.
`;
}

// ---------------------------------------------------------------------------
// Search skill
// ---------------------------------------------------------------------------

function buildSearchSkill(siteUrl: string, abs: AbsoluteUrl): string {
  const intentList = SEARCH_TIME_INTENT_VALUES.map((v) => `\`${v}\``).join(" \\| ");
  return `# Skill: Search Local Pulse events

Search public events on Local Pulse — a live event-poster discovery platform
for the Netherlands — and receive compact cards with direct frontend URLs.

## When to use

When a user asks what's happening in a city, what to do this weekend, or
wants to find events matching a query (genre, venue, keyword). **Read-only.**
For writes, see the \`publish-draft\` skill.

## Endpoint

\`POST ${abs("/mcp")}\` — JSON-RPC 2.0 over Streamable HTTP.

- **No auth required** for read tools.
- Required headers: \`Content-Type: application/json\`,
  \`Accept: application/json, text/event-stream\`.
- Streamable HTTP handshake: send \`initialize\` first, then
  \`notifications/initialized\` (returns 202), then \`tools/call\`. This
  endpoint is stateless — no \`Mcp-Session-Id\` header is issued and none
  needs to be replayed.

## Tool

\`${TOOL_SEARCH_EVENTS}\` — the canonical wire name. Always retrieve the
authoritative \`inputSchema\` via the MCP \`tools/list\` method, or fetch
\`${abs("/.well-known/mcp/server-card.json")}\` (the server card now
embeds each tool's \`inputSchema\` — same projection \`tools/list\` returns).

## Input

| Field | Type | Notes |
|---|---|---|
| \`query\` | string | Free-text search. Default \`""\`. |
| \`city\` | string | Optional. Free-text or city slug (server resolves). |
| \`time_intent\` | enum | One of: ${intentList}. Optional. |
| \`timezone\` | string | IANA timezone. **Requires \`time_intent\`.** |
| \`limit\` | number | ${SEARCH_LIMIT.MIN}–${SEARCH_LIMIT.MAX} (default ${SEARCH_LIMIT.DEFAULT}). |
| \`cursor\` | number | Numeric offset, ${SEARCH_CURSOR.MIN}–${SEARCH_CURSOR.MAX} (default ${SEARCH_CURSOR.DEFAULT}). Pass \`next_cursor\` from a prior response. |

Schemas and limits are also surfaced as JSON Schema via \`tools/list\` and
the server card.

## Response

\`structuredContent\`:

\`\`\`json
{
  "results": [
    {
      "poster_id": "string",
      "title": "string",
      "event_datetime": "ISO 8601 or null",
      "venue_name": "string or null",
      "venue_city": "string or null",
      "tags": ["string", "..."],
      "pricing": {
        "free": false,
        "amount": 18,
        "min": null,
        "max": null,
        "currency": "EUR"
      },
      "ticketing_url": "https://shop.example.com/... or null",
      "previews": ["https://artistx.bandcamp.com/...", "..."],
      "has_more_previews": false,
      "frontend_url": "https://${urlHost(siteUrl)}/events/<city>/e/<slug>--<id>/"
    }
  ],
  "cursor": 0,
  "next_cursor": 10
}
\`\`\`

\`next_cursor\` is \`null\` when no more pages. Render \`frontend_url\`
as-is. \`previews\` is capped at ${CARD_PREVIEWS_CAP} canonical URLs; call
\`localpulse.events.get_detail\` with \`sections=[\"media\"]\` for up to
${MEDIA_PREVIEWS_CAP} preview URLs (\`has_more_previews\` signals
truncation).

## Datetime shape — read vs. write

Read responses flatten event datetimes into two fields: a single ISO string
on \`event_datetime\`, plus an array of ISO strings on \`event_datetimes\`.
The write side is different — \`localpulse events publish\` takes a structured
\`event_datetime_ranges\` array of \`{start, stop?}\` entries. Round-tripping
from a search result into an edit or a new draft means translating the flat
strings into ranges. See the \`publish-draft\` skill and
\`${abs("/.well-known/localpulse/event-schema.json")}\`.

## Errors

- \`-32602 invalid_params\` — bad \`time_intent\`, \`timezone\` without
  \`time_intent\`, out-of-range \`limit\`/\`cursor\`, or unknown fields.
- \`-32601 method_not_found\` — wrong tool name (use \`${TOOL_SEARCH_EVENTS}\`).

## Worked example

Request:

\`\`\`json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "${TOOL_SEARCH_EVENTS}",
    "arguments": {
      "query": "jazz",
      "city": "amsterdam",
      "time_intent": "weekend",
      "timezone": "Europe/Amsterdam",
      "limit": 5
    }
  }
}
\`\`\`

Successful result:

\`\`\`json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "structuredContent": {
      "results": [/* up to 5 cards */],
      "cursor": 0,
      "next_cursor": null
    },
    "content": [{"type": "text", "text": "5 events found"}],
    "isError": false
  }
}
\`\`\`

## See also

- Capability manifest: \`${abs("/.well-known/localpulse/index.json")}\`
- MCP server card: \`${abs("/.well-known/mcp/server-card.json")}\`
- API catalog: \`${abs("/.well-known/api-catalog")}\`
`;
}

// ---------------------------------------------------------------------------
// Publish skill
// ---------------------------------------------------------------------------

function buildPublishSkill(abs: AbsoluteUrl): string {
  const exitCodeLines = EXIT_CODES.map((c) => `- \`${c.code}\` ${c.meaning}`).join("\n");
  const auditLines = AUDIT_CHECKS.map(
    (c) => `- **${c.section}** — required: ${c.required}. ${c.checks}`,
  ).join("\n");
  const embedList = EMBED_PLATFORMS.map((p) => `\`${p}\``).join(", ");
  return `# Skill: Publish a Local Pulse event

Create and publish a structured event (title, datetime, venue, description,
poster image) to Local Pulse via the \`localpulse\` CLI. Events become
publicly discoverable in seconds.

CLI version: **${CLI_VERSION}**.

## When to use

When a user has event details and wants to list them on Local Pulse. The
agent constructs an \`event.json\` payload that matches \`EventDraftData\`,
runs offline lint, then publishes.

## Authentication

The CLI requires a token (format \`lp_cli_<uuid>_<secret>\`). Two pairing paths:

### Recommended for agents — device-code (RFC 8628; no token paste)

\`\`\`
localpulse auth login --device
\`\`\`

The CLI POSTs \`${abs(DEVICE_CODE_PATHS.CODE)}\` to start a pairing,
prints a short \`user_code\` + verification URL to its operator, then
polls \`${abs(DEVICE_CODE_PATHS.TOKEN)}\` (\`grant_type=${DEVICE_CODE.RFC8628_GRANT_TYPE}\`)
until the operator approves it in a browser. The minted \`lp_cli_*\`
token is delivered straight to the polling CLI; the operator never sees
it. Total human time at the approval click: ~15 seconds.

### Manual — token paste

- Operator mints a token at \`${abs("/dev")}\` (the token-management UI
  is client-rendered; this step needs a real browser, not an HTTP
  agent).
- The CLI accepts the token three ways:
  - \`localpulse auth login --token lp_cli_...\` (persists to
    \`~/.config/localpulse/credentials.json\`)
  - \`LP_TOKEN=lp_cli_... localpulse <cmd>\` (per-command env var,
    highest priority)
  - \`localpulse auth login\` interactively prompts for the token

## Install

- \`bunx @localpulse/cli@${CLI_VERSION}\` — zero-install, one-off.
- \`bun add -g @localpulse/cli\` — repeated use. Symlink at
  \`~/.bun/bin/localpulse\`.

\`@localpulse/cli\` is a Bun package; if you only have Node, run via
\`bunx\` from a Bun runtime.

## Agent flow

1. **Get the schema** — \`GET ${abs("/.well-known/localpulse/event-schema.json")}\`
   (JSON Schema, generated from the same Zod schema the publish path
   validates against). Build \`event.json\` against it.
2. **Get a worked example** —
   \`GET ${abs("/.well-known/localpulse/event-example.json")}\` returns a
   minimal payload that passes both schema and audit. Copy + edit.
3. **Read the editorial charter** —
   \`GET ${abs("/.well-known/localpulse/charter.md")}\` (the canonical
   prose; each audit finding cites a section here via its
   \`charter_anchor\` and ships an \`inline_rule\` summary inline).
4. **Lint locally** — \`localpulse drafts lint event.json --json\`. Output:
   \`{ "audit_pass": false, "findings": [{field, message, action}] }\`.
   Iterate on findings until clean.
5. **Publish** — \`localpulse events publish event.json poster.jpg --json\`.
   The audit blocks any finding; non-music events declare
   \`is_music_event: false\` in the JSON to skip the music-specific gates
   (embeds, performers/entities). Prints the live event URL.

The CLI accepts \`event.json\` as \`-\` for stdin:
\`cat event.json | localpulse events publish - poster.jpg --json\`.

\`--json\` is supported on every subcommand and is the recommended output
mode for agents.

## Schema cheat-sheet

Required fields (the audit blocks publish if any are missing):

${auditLines}

Limits worth knowing without re-fetching the schema:

- \`title\` ≤ ${MAX_TITLE_LENGTH} chars; \`venue_name\` ≤ ${MAX_VENUE_NAME_LENGTH} chars.
- \`description\` is a nested block: \`{intro, lineup_focus, experience_focus}\` — each slot a single string with sentence-count windows enforced via \`Intl.Segmenter\` (intro 1–2 sentences, body slots ≤4 sentences). The combined slot text totals ≤${MAX_DESCRIPTION_LENGTH} chars after the CLI flattens it (limit shared with the legacy ${MAX_DESCRIPTION_PARAGRAPH_COUNT}-paragraph wire shape). See the \`description\` section of the editorial charter.
- \`event_datetime_ranges\` — up to ${MAX_DATETIME_RANGES} entries, each
  \`{start, stop?}\` with ISO 8601 with explicit offset; \`Z\` and naive
  rejected (e.g. \`2026-05-21T20:00:00+02:00\`; \`stop ≥ start\`).
- \`performers\` — up to ${MAX_PERFORMERS_COUNT}; \`tags\` — up to ${MAX_TAGS}.
- \`embed_urls\` — up to ${MAX_EMBED_URLS}; \`platform\` must be one of:
  ${embedList}. **Inventing other platforms gets rejected.**
- Media: \`.jpg .jpeg .png .webp\` (image), \`.mp4 .mov .m4v .webm\` (video).
  One primary + up to two extras.

## Audit JSON

${AUDIT_JSON_NOTE}

The full editorial charter (which the audit derives from) is at
\`${abs("/.well-known/localpulse/charter.md")}\` — fetch it once per
session if your agent will produce many drafts.

## Updating an existing event

\`localpulse events edit <poster_id> --set key=value\` — use this rather
than re-publishing. Editable fields are listed in the
\`event-schema.json\` and in \`localpulse events edit --help\`.

## Exit codes

${exitCodeLines}

\`localpulse events publish\` exits **\`1\` (general/validation error)** when
the audit blocks. It is **not** a separate exit code from validation.

## See also

- Capability manifest: \`${abs("/.well-known/localpulse/index.json")}\`
- Event JSON Schema: \`${abs("/.well-known/localpulse/event-schema.json")}\`
- Event example: \`${abs("/.well-known/localpulse/event-example.json")}\`
- Audit checks: \`${abs("/.well-known/localpulse/audit-checks.json")}\`
- Charter: \`${abs("/.well-known/localpulse/charter.md")}\`
`;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function urlHost(siteUrl: string): string {
  try {
    return new URL(siteUrl).host;
  } catch {
    return siteUrl.replace(/^https?:\/\//, "").replace(/\/$/, "");
  }
}
