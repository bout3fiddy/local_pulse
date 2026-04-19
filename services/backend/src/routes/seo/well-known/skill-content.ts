/**
 * Agent-Skill bodies served at `/.well-known/agent-skills/<slug>/SKILL.md`.
 *
 * Kept as inline TypeScript strings (rather than `.md` files) so the
 * backend bundle has no runtime filesystem dependency and sha256 digests
 * are deterministic across environments.
 */

export const SEARCH_EVENTS_SKILL = `# Skill: Search Local Pulse events

Search public events on Local Pulse — a live event-poster discovery platform
for the Netherlands — and receive compact cards with direct frontend URLs.

## When to use

When a user asks what's happening in a city, what to do this weekend, or
wants to find events matching a query (genre, venue, keyword).

## Endpoint

\`POST https://localpulse.nl/mcp\` (JSON-RPC 2.0 over Streamable HTTP).
MCP Server Card: \`/.well-known/mcp/server-card.json\`.

## Tool

\`localpulse.search.events\`

## Input

| Field | Type | Notes |
|---|---|---|
| \`query\` | string | Free-text search. |
| \`city\` | string | Optional city slug (e.g. \`amsterdam\`). |
| \`time_intent\` | enum | \`today\` / \`this_weekend\` / \`date_range\`. |
| \`timezone\` | string | IANA timezone; defaults to \`Europe/Amsterdam\`. |
| \`limit\` | number | 1–50. |
| \`cursor\` | string | Pagination token from a prior response. |

Authoritative Zod schema lives in
\`libs/api-contracts/src/mcp/tools.ts#SearchEventsArgsSchema\`.

## Response

\`structuredContent.events\` — array of
\`{ poster_id, title, starts_at, venue, url, ... }\`. The \`url\` is the
canonical frontend route; render it as-is.

## Example

\`\`\`json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "localpulse.search.events",
    "arguments": { "query": "jazz", "city": "amsterdam", "limit": 5 }
  }
}
\`\`\`

## See also

- Developer docs: https://localpulse.nl/dev
- API catalog: \`/.well-known/api-catalog\`
`;

export const PUBLISH_DRAFT_SKILL = `# Skill: Publish a Local Pulse event

Create and publish a structured event (title, datetime, venue, description,
poster image) to Local Pulse via the \`localpulse\` CLI. Events become
publicly discoverable in seconds.

## When to use

When a user has event details and wants to list them on Local Pulse.
Requires a Local Pulse CLI auth token — pair the device with
\`localpulse auth login\`.

## Tooling

The \`localpulse\` CLI (\`@localpulse/cli\`) is the only write surface. MCP
and the web app are read-only for third-party agents.

\`\`\`
bun add -g @localpulse/cli
localpulse auth login
\`\`\`

## Flow

1. **Lint** the JSON draft locally —
   \`localpulse drafts lint event.json\` runs schema + editorial audit
   offline (exit 10 on schema fail, 20 on audit warnings).
2. **Publish** the event + poster —
   \`localpulse publish event.json poster.jpg\` runs the audit
   (blocking; \`--force\` bypasses), uploads media, creates + publishes
   the draft in a single call, and prints the live event URL. Use
   \`--dry-run\` to validate without uploading.

Draft-first alternative (publish later from the web editor):
\`localpulse drafts create event.json poster.jpg\` — same upload pipeline,
leaves the draft at \`ready\` status, audit only warns.

## Quality bar

The editorial charter defines voice, specificity, and tag discipline. It
is rendered at https://localpulse.nl/dev under the **Charter** tab and
lives in-repo at \`packages/lp-cli/src/guides/draft-quality.md\`.

## Exit codes

- \`0\` success
- \`10\` schema validation failed
- \`20\` audit warnings (warn on \`drafts create\` / \`drafts lint\`; block on \`publish\`)
- \`30\` auth error
- \`40\` network error

Full reference: \`localpulse --help\` and https://localpulse.nl/dev.
`;
