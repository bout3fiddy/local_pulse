export const NAV_ITEMS = [
  { id: "overview", label: "Overview" },
  { id: "quickstart", label: "Quickstart" },
  { id: "auth", label: "Authentication" },
  { id: "transport", label: "Transport Protocol" },
  { id: "tools", label: "Tool Reference" },
  { id: "workflows", label: "Workflow Recipes" },
  { id: "limits", label: "Limits & Constraints" },
  { id: "errors", label: "Errors & Troubleshooting" },
  { id: "security", label: "Security Model" },
  { id: "faq", label: "FAQ" },
] as const;

export const CLI_NAV_ITEMS = [
  { id: "cli-install", label: "Install" },
  { id: "cli-auth", label: "Authentication" },
  { id: "cli-ingest", label: "Ingest" },
  { id: "cli-search", label: "Search" },
] as const;

export type NavSectionId = (typeof NAV_ITEMS)[number]["id"] | (typeof CLI_NAV_ITEMS)[number]["id"];
export type SnippetKey = "initialize" | "tools-list" | "search";
export type CodeLang = "bash" | "json" | "text" | "yaml";

export type ToolDoc = {
  name: string;
  purpose: string;
  arguments: string[];
  notes: string[];
};

export type OverviewUsageExample = {
  heading: string;
  purpose: string;
  prompt: string;
  agentActions: string[];
  aftermath: string;
};

export const OVERVIEW_AT_A_GLANCE = [
  {
    topic: "Transport",
    detail: "JSON-RPC over Streamable HTTP at /mcp.",
  },
  {
    topic: "MCP mode",
    detail:
      "Public read-only tools for event search and detail lookup.",
  },
  {
    topic: "Submission path",
    detail:
      "Authenticated event submission moved to the `localpulse` CLI and the website ingestion API.",
  },
  {
    topic: "CLI auth",
    detail:
      "Create a CLI token on this page, then run `localpulse auth login` to store it for `localpulse ingest`.",
  },
] as const;

export const TOOL_DOCS: ToolDoc[] = [
  {
    name: "localpulse.search.events",
    purpose: "Searches public events with compact cards and frontend URLs.",
    arguments: [
      "query: string (max 200)",
      "city: optional string",
      "time_intent: optional today|weekend",
      "timezone: optional IANA timezone (required when time_intent is used)",
      "limit: 1-25",
      "cursor: 0-200",
    ],
    notes: ["If cursor >= max window, results are empty by design."],
  },
  {
    name: "localpulse.events.get_summary",
    purpose: "Returns a compact event summary by poster id.",
    arguments: ["poster_id: required string"],
    notes: ["Returns 404 if the event is not publicly visible."],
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
  },
];

export const QUICKSTART_SNIPPETS: {
  key: SnippetKey;
  label: string;
  code: string;
}[] = [
  {
    key: "initialize",
    label: "Initialize",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'`,
  },
  {
    key: "tools-list",
    label: "List tools",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'`,
  },
  {
    key: "search",
    label: "Search (read)",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"localpulse.search.events","arguments":{"query":"music","city":"Amsterdam","limit":5}}}'`,
  },
];

export const WORKFLOW_SNIPPETS = [
  {
    heading: "Read-only event search",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"localpulse.search.events","arguments":{"query":"music","city":"Amsterdam","limit":5}}}'`,
  },
  {
    heading: "Inspect one event in more detail",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"localpulse.events.get_detail","arguments":{"poster_id":"<poster_id>","sections":["event","venue","links"]}}}'`,
  },
  {
    heading: "Submit an event via the CLI",
    code: `# 1) Authenticate the CLI once
localpulse auth login --token "$LP_TOKEN"

# 2) Generate a research template and fill it in
localpulse ingest --generate-skeleton > research.json

# 3) Submit a poster with the research payload
localpulse ingest ./poster.jpg --research research.json`,
  },
] as const;

export const OVERVIEW_USAGE_EXAMPLES: OverviewUsageExample[] = [
  {
    heading: "Search events",
    purpose: "Ask an AI Agent to discover public events for you.",
    prompt: `Use Local Pulse MCP to find 3 jazz events in Amsterdam this weekend.
Return a shortlist with title, date/time, venue, and Local Pulse URL.
Then fetch one deeper detail view per shortlisted event and summarize each in one line.`,
    agentActions: [
      "Calls `localpulse.search.events` with `time_intent` + `timezone` to get compact event cards.",
      "Uses `poster_id` values to call `localpulse.events.get_summary` or `localpulse.events.get_detail` for richer context.",
      "Returns only the top candidates with clear links for user follow-up.",
    ],
    aftermath:
      "You get compact event cards and frontend URLs. The agent can then call `localpulse.events.get_summary` or `localpulse.events.get_detail` for any `poster_id` to enrich the shortlist.",
  },
  {
    heading: "Research + submit",
    purpose:
      "Ask an AI Agent to use read-only MCP for context gathering, then produce a structured research payload for CLI submission.",
    prompt: `Prepare a Local Pulse submission for https://example.com/event.
Use Local Pulse MCP for read-only discovery of existing events and venues.
Run web search to collect entity context:
- Find official event, venue, organizer, ticketing, and artist pages.
- Find social profiles for key entities and add short factual notes about who they are.
- Prefer scrapeable canonical URLs (avoid shorteners, login-only pages, or blocked pages).

Then produce:
- a \`--research\` JSON payload with performers, organizer, venue, event, and context sections
- a \`localpulse ingest\` command referencing the research file
- a short rationale for every supplied field`,
    agentActions: [
      "Uses `localpulse.search.events` and `localpulse.events.get_detail` to gather adjacent event context and compare naming, venue, and date patterns.",
      "Builds a structured research payload with performers, organizer, venue, and event metadata.",
      "Returns a ready-to-run `localpulse ingest ... --research research.json` command instead of attempting any MCP write.",
    ],
    aftermath:
      "Submission happens through the CLI with a structured research payload. MCP stays read-only, while the CLI talks to the production upload pipeline.",
  },
];

export const ADVANCED_USE_CASE_SUMMARY =
  "If users connect Local Pulse MCP to personal AI agents, those agents can continuously discover events that match the user's interests and profile. Personalization can stay inside the user's own agent workflow instead of requiring Local Pulse to build centralized user-tracking recommender systems.";

export const ADVANCED_USE_CASE_POINTS = [
  "User-specific preference memory can remain local to the agent (favorite genres, recurring venues, artists, and timing preferences).",
  "The agent can proactively run `localpulse.search.events` and `localpulse.events.get_detail` on a schedule, then produce short curated digests for the user.",
  "The user controls what profile context is used, while Local Pulse focuses on high-quality public event data plus a separate authenticated CLI ingestion flow.",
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

export const MESSAGE_ENVELOPE_EXAMPLE = `{
  "jsonrpc": "2.0",
  "id": 123,
  "method": "tools/call",
  "params": {
    "name": "localpulse.search.events",
    "arguments": {"query": "music"}
  }
}`;

export const AUTHENTICATION_POINTS = [
  "MCP read tools are public. `/mcp` does not require bearer-token authentication.",
  "Authenticated submission uses CLI tokens formatted as `lp_cli_<token_id>_<secret>`.",
  "Store CLI credentials in `LP_TOKEN` and optionally `LP_API_URL`.",
  "Token TTL is 30 days.",
  "Max active tokens per user is 1.",
  "Token metadata can be listed, but plaintext token values are shown only at creation time.",
] as const;

export const TRANSPORT_POINTS = (
  deploymentLabel: string,
  serverUrl: string,
): string[] => [
  `Deployment: \`${deploymentLabel}\``,
  `Endpoint: \`${serverUrl}\``,
  "JSON-RPC version: `2.0`",
  "Request methods: `initialize`, `tools/list`, `tools/call`",
  "Notification methods like `notifications/initialized` are accepted.",
  "`ping` returns an empty result object.",
];

export const QUICKSTART_SETUP_POINTS = (
  deploymentLabel: string,
  serverUrl: string,
): string[] => [
  `Deployment detected: ${deploymentLabel}. Set the MCP endpoint to \`${serverUrl}\`.`,
  "Export environment variables for the read-only MCP endpoint and, if needed, for the CLI API base URL.",
  "The `localpulse` CLI uses `/api/cli/*` for reads and `/api/v1/*` for writes; it does not proxy through `/mcp`.",
  "Call `initialize` and `tools/list` before invoking tool methods.",
  "Read calls are public. Use `localpulse ingest` and `localpulse status` for authenticated submission and polling.",
];

export const ERROR_POINTS = [
  "`-32601`: unknown method or unknown tool.",
  "`-32602`: invalid params or safe-URL validation failure.",
  "`-32603`: internal server/tool execution failure.",
  "`401` from CLI upload/status routes: missing or invalid CLI token.",
  "`403` from `/api/v1/runs/<run_id>/status`: the run belongs to a different authenticated principal.",
  "`404` from `/api/v1/runs/<run_id>/status`: the run id is unknown.",
] as const;

export const STARTUP_CHECKLIST_POINTS = [
  "Missing CLI token: run `localpulse auth login --token ...` or set `LP_TOKEN` before calling `localpulse ingest`.",
  "Endpoint mismatch: ensure client `url` points to `https://localpulse.nl/mcp`.",
  "If `initialize` returns `text/html`, your client is pointed at a webpage or retired host; use the production endpoint `https://localpulse.nl/mcp`.",
  "Service unavailable: verify the website runtime is reachable from your client network.",
] as const;

export const SECURITY_POINTS = [
  "MCP is intentionally unauthenticated and read-only for discovery flows.",
  "CLI tokens are required for `/api/v1/upload` and `/api/v1/runs/<run_id>/status`.",
  "Token secret is hashed server-side; only the hash is stored.",
  "Uploads and run-status polling are ownership-scoped to the authenticated principal.",
  "The MCP surface cannot mutate drafts, media, or publish content.",
] as const;

export const FAQ_DOC_POINTS = [
  {
    heading: "Can MCP submit events?",
    answer:
      "No. The MCP surface is read-only. Use the `localpulse` CLI for authenticated event submission and run-status polling.",
  },
  {
    heading: "Can I use this server from Codex config?",
    answer:
      "Yes. Configure the read-only MCP endpoint with `url` in your MCP client config, then use the `localpulse` CLI separately when you need authenticated submission.",
  },
  {
    heading: "Why does `localpulse status` return forbidden or not found?",
    answer:
      "A `403` means the run belongs to a different authenticated principal. A `404` means the run id is unknown or no longer available.",
  },
] as const;

export const FAQ_ACCORDION_ITEMS = [
  {
    id: "faq-submit",
    question: "Can MCP submit events?",
    answer:
      "No. The MCP surface is read-only. Use the `localpulse` CLI for authenticated event submission and run-status polling.",
  },
  {
    id: "faq-config",
    question: "Can I use this server from Codex config?",
    answer:
      "Yes. Configure the read-only MCP endpoint with `url` in your MCP client config, then use the `localpulse` CLI separately when you need authenticated submission.",
  },
  {
    id: "faq-status",
    question: "Why does `localpulse status` return forbidden or not found?",
    answer:
      "A `403` means the run belongs to a different authenticated principal. A `404` means the run id is unknown or no longer available.",
  },
] as const;

// ---------------------------------------------------------------------------
// CLI documentation content
// ---------------------------------------------------------------------------

export const CLI_INSTALL_POINTS = [
  "The `localpulse` CLI requires [Bun](https://bun.sh) (v1.3+). Install Bun first if you haven't already.",
  "Clone the repo and link the CLI: `cd packages/lp-cli && bun link`.",
  "Or run directly without linking: `bun run packages/lp-cli/src/index.ts`.",
  "Two environment variables are available: `LP_TOKEN` (override stored auth token) and `LP_API_URL` (override API base URL, default `https://localpulse.nl`).",
] as const;

export const CLI_AUTH_POINTS = [
  "Create a CLI token on this page using the token setup button above.",
  "Run `localpulse auth login --token <token>` to store it. Without `--token`, the CLI prompts interactively.",
  "Tokens follow the format `lp_cli_<uuid>_<secret>` and are stored at `~/.config/localpulse/credentials.json`.",
  "Set `LP_TOKEN` as an environment variable to skip stored credentials (useful in CI).",
  "Run `localpulse auth logout` to remove stored credentials.",
] as const;

export type CliIngestMode = {
  flag: string;
  label: string;
  description: string;
};

export const CLI_INGEST_MODES: CliIngestMode[] = [
  {
    flag: "(default)",
    label: "Draft",
    description:
      "Creates a draft and uploads media. Review on the publish dashboard before processing.",
  },
  {
    flag: "--force",
    label: "Direct",
    description:
      "Bypasses drafts and submits directly to the ingestion pipeline. Use for automated workflows.",
  },
  {
    flag: "--dry-run",
    label: "Validate",
    description:
      "Checks that all inputs are valid without uploading anything.",
  },
];

export type CliResearchSection = {
  name: string;
  fields: string[];
};

export const CLI_INGEST_RESEARCH_SECTIONS: CliResearchSection[] = [
  {
    name: "performers[]",
    fields: [
      ".name — full name (required per performer)",
      ".type — what they are: DJ, band, speaker, visual artist",
      ".genre — style or genre: techno, jazz, stand-up comedy",
      ".socials[] — profile URLs: Instagram, RA, Bandcamp",
      ".context — bio, residencies, notable releases",
    ],
  },
  {
    name: "organizer",
    fields: [
      ".name — collective, promoter, or brand name (required)",
      ".socials[] — profile URLs",
      ".context — history, reputation, previous events",
    ],
  },
  {
    name: "venue",
    fields: [
      ".name — venue name",
      ".city — city name",
      ".google_place_id — Google Places ID (skips venue matching)",
      ".context — capacity, room layout, vibe, accessibility",
    ],
  },
  {
    name: "event",
    fields: [
      ".title — event name",
      '.date — ISO 8601 datetime (e.g. "2026-03-14T22:00:00+01:00")',
      ".type — club night, festival, exhibition, workshop, concert",
      '.price — ticket price info: "€15-25", "Free", "Sold out"',
      ".urls[] — source pages: RA, venue site, Facebook event",
      ".ticket_url — direct ticketing / purchase URL",
      ".context — schedule, door policy, age restrictions",
    ],
  },
  {
    name: "context",
    fields: [
      "Free-form text for anything that doesn't fit above: scene background, cross-references, corrections.",
    ],
  },
];

export const CLI_INGEST_FLAGS = [
  { flag: "--title <text>", description: "Override event title" },
  { flag: "--date <iso8601>", description: "Override event date/time" },
  { flag: "--city <text>", description: "Override city" },
  { flag: "--venue <text>", description: "Override venue name" },
  { flag: "--google-place-id <id>", description: "Override Google Places ID" },
  { flag: "--urls <url>...", description: "Override source URLs" },
  { flag: "--ticket-url <url>", description: "Override ticketing URL" },
  { flag: "--context <text>", description: "Append extra context" },
  { flag: "--extra-media <file>...", description: "Up to 2 additional poster images" },
] as const;

export const CLI_INGEST_EXAMPLES = {
  skeleton: `localpulse ingest --generate-skeleton > research.json`,
  draft: `localpulse ingest ./poster.jpg --research research.json`,
  force: `localpulse ingest ./poster.jpg --research research.json --force`,
  dryRun: `localpulse ingest ./poster.jpg --research research.json --dry-run`,
} as const;

export const CLI_SEARCH_POINTS = [
  "Usage: `localpulse search <query>` — free-text search across all events.",
  "`--city <text>` — filter results by city.",
  "`--date today|weekend` — filter by time intent.",
  "`--tz <timezone>` — IANA timezone, required when using `--date`.",
  "`--limit <n>` — results per page (1-25, default 10).",
  "`--cursor <n>` — pagination offset for additional pages.",
] as const;

export const CLI_SEARCH_EXAMPLE = `localpulse search "techno amsterdam" --city Amsterdam --date weekend --tz Europe/Amsterdam`;
