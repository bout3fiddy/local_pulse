/**
 * MCP-specific devdocs copy and data. The CLI side lives in `./cliContent.ts`
 * and is imported from `@localpulse/cli/docs`.
 *
 * Content is organized under Divio's four documentation quadrants: Tutorial
 * (learning-oriented), How-to (problem-oriented), Reference (information-
 * oriented), Explanation (understanding-oriented). See `types.ts` for the
 * full nav id list.
 */

import { isNavSectionLink, type HowToRecipe, type NavItem, type QuadrantId } from "./types";

// ---------------------------------------------------------------------------
// Nav — quadrant-grouped
// ---------------------------------------------------------------------------

export const NAV_ITEMS: NavItem[] = [
  { id: "mcp-group-tutorial", label: "Tutorial", quadrant: "tutorial", groupHeader: true },
  { id: "mcp-tutorial-first-search", label: "Your first MCP search", quadrant: "tutorial" },

  { id: "mcp-group-howto", label: "How-to", quadrant: "how-to", groupHeader: true },
  { id: "mcp-howto-filters", label: "Search by city and date", quadrant: "how-to" },
  { id: "mcp-howto-detail", label: "Fetch event detail efficiently", quadrant: "how-to" },
  { id: "mcp-howto-handoff", label: "Hand off to CLI for submission", quadrant: "how-to" },
  { id: "mcp-howto-paginate", label: "Paginate past 25 results", quadrant: "how-to" },

  { id: "mcp-group-reference", label: "Reference", quadrant: "reference", groupHeader: true },
  { id: "mcp-ref-transport", label: "Transport & endpoint", quadrant: "reference" },
  { id: "mcp-ref-tools", label: "Tools", quadrant: "reference" },
  { id: "mcp-ref-limits", label: "Limits", quadrant: "reference" },
  { id: "mcp-ref-errors", label: "Error codes", quadrant: "reference" },

  { id: "mcp-group-explanation", label: "Explanation", quadrant: "explanation", groupHeader: true },
  { id: "mcp-explain-readonly", label: "Why MCP is read-only", quadrant: "explanation" },
  { id: "mcp-explain-clients", label: "Clients & config drop-ins", quadrant: "explanation" },
  { id: "mcp-explain-scope", label: "Data scope & freshness", quadrant: "explanation" },
];

/** Flat list of section-link ids in reading order, for scrollspy + prev/next. */
export const MCP_SECTION_ITEMS: NavItem[] = NAV_ITEMS.filter(isNavSectionLink);

// ---------------------------------------------------------------------------
// Reference data — tools, limits, errors, transport
// ---------------------------------------------------------------------------

type ToolDoc = {
  name: string;
  purpose: string;
  arguments: string[];
  notes: string[];
  /** Trimmed JSON-RPC result payload showing the shape the tool returns. */
  sampleResponse: string;
};

export const TOOL_DOCS: ToolDoc[] = [
  {
    name: "localpulse.search.events",
    purpose: "Searches public events with compact cards and frontend URLs.",
    arguments: [
      "query: string (max 200)",
      "city: optional string",
      "time_intent: optional today|weekend|upcoming",
      "timezone: optional IANA timezone (required when time_intent is used)",
      "limit: 1-25",
      "cursor: 0-200",
    ],
    notes: ["If cursor >= max window, results are empty by design."],
    sampleResponse: `{
  "events": [
    {
      "poster_id": "7b9c2f10-…",
      "title": "Transient — label night",
      "venue": "De School",
      "city": "Amsterdam",
      "starts_at": "2026-04-26T22:00:00+02:00",
      "url": "https://localpulse.nl/event/transient-label-night-…"
    }
  ],
  "cursor": 5,
  "has_more": true
}`,
  },
  {
    name: "localpulse.events.get_summary",
    purpose: "Returns a compact event summary by poster id.",
    arguments: ["poster_id: required string"],
    notes: ["Returns 404 if the event is not publicly visible."],
    sampleResponse: `{
  "poster_id": "7b9c2f10-…",
  "title": "Transient — label night",
  "venue": "De School",
  "city": "Amsterdam",
  "starts_at": "2026-04-26T22:00:00+02:00",
  "ends_at": "2026-04-27T06:00:00+02:00",
  "tags": ["techno", "electro"],
  "url": "https://localpulse.nl/event/transient-label-night-…"
}`,
  },
  {
    name: "localpulse.events.get_detail",
    purpose: "Returns bounded event detail sections by poster id.",
    arguments: [
      "poster_id: required string",
      "sections: optional array of event|poster|performers|venue|media|pulse_script|links",
    ],
    notes: [
      "Use sections to control payload size and only fetch what you need.",
    ],
    sampleResponse: `{
  "event": {
    "poster_id": "7b9c2f10-…",
    "title": "Transient — label night",
    "description": "A four-room label night …",
    "starts_at": "2026-04-26T22:00:00+02:00",
    "pricing": { "free": false, "amount": 18, "currency": "EUR" }
  },
  "venue": { "name": "De School", "city": "Amsterdam" },
  "links": [
    { "role": "tickets", "url": "https://…" },
    { "role": "event_page", "url": "https://…" }
  ]
}`,
  },
];

export const TRANSPORT_FACTS = [
  "Endpoint: `https://localpulse.nl/mcp`.",
  "Transport: JSON-RPC 2.0 over Streamable HTTP.",
  "Auth: none — reads are public. CLI token only needed for submission.",
  "Content-type: `application/json` on requests and responses.",
] as const;

export const LIMIT_ROWS = [
  {
    parameter: "localpulse.search.events.limit",
    bound: "1-25",
    notes: "Maximum result count per request.",
  },
  {
    parameter: "localpulse.search.events.cursor",
    bound: "0-200",
    notes: "Requests beyond 200 return an empty page.",
  },
  {
    parameter: "localpulse.events.get_detail.sections",
    bound: "1-6",
    notes: "Use section filters to keep payloads bounded.",
  },
  {
    parameter: "localpulse.search.events.timezone",
    bound: "Required when time_intent is set",
    notes: "Use an IANA timezone (for example Europe/Amsterdam).",
  },
] as const;

export const ERROR_POINTS = [
  "`-32601`: unknown method or unknown tool.",
  "`-32602`: invalid params or safe-URL validation failure.",
  "`-32603`: internal server/tool execution failure.",
  "`401` from CLI upload routes: missing or invalid CLI token.",
  "`403` from CLI routes: the resource belongs to a different authenticated principal.",
] as const;

export const STARTUP_CHECKLIST_POINTS = [
  "Endpoint mismatch: ensure client `url` points to `https://localpulse.nl/mcp`.",
  "If `initialize` returns `text/html`, your client is pointed at a webpage or retired host; use the production endpoint `https://localpulse.nl/mcp`.",
  "Service unavailable: verify the website runtime is reachable from your client network.",
] as const;

// ---------------------------------------------------------------------------
// Tutorial — "Your first MCP search"
// ---------------------------------------------------------------------------

export type TutorialStepDef = {
  title: string;
  body: string;
  code?: string;
  verify?: string;
};

export const TUTORIAL_FIRST_SEARCH_STEPS: TutorialStepDef[] = [
  {
    title: "Point your MCP client at the endpoint",
    body: "Add a single entry to your MCP client config. No tokens, no keys — read access is open.",
    code: `// Claude Desktop (claude_desktop_config.json)
{
  "mcpServers": {
    "localpulse": { "url": "https://localpulse.nl/mcp" }
  }
}`,
    verify: "Restart your MCP client. Local Pulse should appear in the server list.",
  },
  {
    title: "Ask it to list the tools",
    body: "Your client calls `tools/list` on startup. You should see three tool names: `localpulse.search.events`, `localpulse.events.get_summary`, and `localpulse.events.get_detail`.",
    verify: "If you don't see those three names, the endpoint is wrong — double-check step 1.",
  },
  {
    title: "Run your first search",
    body: "Ask your agent: \"Find me 3 techno events in Amsterdam this weekend.\" The agent will call `localpulse.search.events` with a `time_intent` of `weekend` and your timezone.",
    verify: "You'll get back a JSON list with `poster_id`, `title`, `venue`, `starts_at`, and a `url` per event.",
  },
  {
    title: "Drill into one event",
    body: "Pick a `poster_id` from the results and ask your agent for more detail. It calls `localpulse.events.get_detail` with the sections you care about (`event`, `venue`, `links`).",
    verify: "The agent returns a structured object. Click the `url` to see the full page.",
  },
  {
    title: "Next",
    body: "For submission, MCP is read-only by design — see \"Have an agent publish for you\" in the CLI tab.",
  },
];

// ---------------------------------------------------------------------------
// How-to recipes
// ---------------------------------------------------------------------------

export const HOWTO_RECIPES: HowToRecipe[] = [
  {
    id: "mcp-howto-filters",
    title: "How to search by city and date",
    goal: "Return upcoming events in a city, scoped to today or this weekend.",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{
    "jsonrpc":"2.0","id":1,"method":"tools/call",
    "params":{"name":"localpulse.search.events","arguments":{
      "query":"techno","city":"Amsterdam",
      "time_intent":"weekend","timezone":"Europe/Amsterdam","limit":10
    }}
  }'`,
    verify: "Response `events[]` is empty only if nothing matches the filter. Drop `time_intent` to widen to all upcoming.",
  },
  {
    id: "mcp-howto-detail",
    title: "How to fetch event detail efficiently",
    goal: "Get only the fields you need via the `sections` filter — keeps the payload bounded.",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{
    "jsonrpc":"2.0","id":1,"method":"tools/call",
    "params":{"name":"localpulse.events.get_detail","arguments":{
      "poster_id":"<poster_id>","sections":["event","venue","links"]
    }}
  }'`,
    verify: "Only the sections you listed come back. Omit `sections` to get the full detail payload.",
  },
  {
    id: "mcp-howto-handoff",
    title: "How to hand off to CLI for submission",
    goal: "Use MCP to check that an event you're about to submit doesn't already exist, then pass control to the CLI.",
    code: `# 1) Check via MCP
curl -s "$LOCAL_PULSE_MCP_URL" ... \\
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{
    "name":"localpulse.search.events",
    "arguments":{"query":"<event title>","city":"Amsterdam","limit":3}
  }}'

# 2) If nothing matches, submit via CLI
bunx @localpulse/cli publish event.json poster.jpg`,
    verify: "For a lighter-touch handoff see \"Have an agent publish for you\" in the CLI tab — the agent discovers the CLI itself.",
  },
  {
    id: "mcp-howto-paginate",
    title: "How to paginate past 25 results",
    goal: "Walk through a result set using `cursor`. Each response includes the next cursor.",
    code: `# Page 1
... "arguments": { "query": "techno", "limit": 25, "cursor": 0 } ...

# Page 2: pass back the returned cursor
... "arguments": { "query": "techno", "limit": 25, "cursor": 25 } ...

# Stop when has_more=false or you hit the 200 cap`,
    verify: "`cursor >= 200` returns an empty page by design — that's the end of the window.",
  },
];

// ---------------------------------------------------------------------------
// Explanation — "Why MCP is read-only", "Clients & config", "Data scope"
// ---------------------------------------------------------------------------

export const EXPLAIN_READONLY_BODY = [
  "MCP tools here never write. Event submission lives on the `localpulse` CLI, behind a token, under a quality audit that blocks low-quality drafts before they land.",
  "That split is deliberate: the CLI is where editorial discipline lives — charter, schema, lint, audit. Keeping MCP read-only means agents can't sidestep the audit by calling a hypothetical `localpulse.events.create` tool. If you want an agent to publish, have it drive the CLI — see the CLI tab's agent tutorial.",
  "The side benefit: MCP needs no auth, so bringing up a new client is one config line.",
] as const;

export type ClientExample = {
  name: string;
  format: "json" | "toml";
  code: string;
  notes?: string;
};

export const EXPLAIN_CLIENTS: ClientExample[] = [
  {
    name: "Claude Desktop",
    format: "json",
    code: `// ~/Library/Application Support/Claude/claude_desktop_config.json
{
  "mcpServers": {
    "localpulse": {
      "url": "https://localpulse.nl/mcp"
    }
  }
}`,
    notes: "Restart Claude Desktop. Local Pulse appears in the hammer-icon tool list.",
  },
  {
    name: "Codex",
    format: "toml",
    code: `# ~/.codex/config.toml
[mcp_servers.localpulse]
url = "https://localpulse.nl/mcp"`,
    notes: "Reload Codex. Tools show up namespaced as `localpulse.*`.",
  },
  {
    name: "Cursor",
    format: "json",
    code: `// ~/.cursor/mcp.json
{
  "mcpServers": {
    "localpulse": { "url": "https://localpulse.nl/mcp" }
  }
}`,
    notes: "Tools are available to Cursor Agent.",
  },
];

export const EXPLAIN_SCOPE_BODY = [
  "Coverage is Amsterdam-centric — the data started as a nightlife-focused poster index and has grown from there. Expect strong recall for techno, electronic, and club events; thinner for stand-up, theater, and niche cultural programming.",
  "Freshness: the index updates as drafts are published. There is no fixed cadence — it is publisher-driven. If you don't find something you think should be there, it's probably not published yet.",
  "Public-only: drafts, unlisted events, and soft-deleted posters are not searchable via MCP.",
] as const;
