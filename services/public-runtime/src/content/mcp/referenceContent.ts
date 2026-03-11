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

export type NavSectionId = (typeof NAV_ITEMS)[number]["id"];
export type SnippetKey = "initialize" | "tools-list" | "search" | "directives";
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
      "Public read-only tools for search, event detail, directives, and safe link opening.",
  },
  {
    topic: "Submission path",
    detail:
      "Authenticated event submission moved to the `lp` CLI and the website ingestion API.",
  },
  {
    topic: "CLI auth",
    detail:
      "Create a CLI token on this page, then store it as `LP_TOKEN` for `lp ingest` and `lp status`.",
  },
  {
    topic: "Run status",
    detail:
      "`lp status <run_id>` polls `/api/v1/runs/<run_id>/status` and remains ownership-scoped to the token owner.",
  },
] as const;

export const TOOL_DOCS: ToolDoc[] = [
  {
    name: "lp.capabilities.get",
    purpose:
      "Returns MCP version, mode, tool list, and links to the onboarding page.",
    arguments: ["No arguments."],
    notes: ["Use this first to discover the current read-only MCP contract."],
  },
  {
    name: "lp.search.events",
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
    name: "lp.events.get_summary",
    purpose: "Returns a compact event summary by poster id.",
    arguments: ["poster_id: required string"],
    notes: ["Returns 404 if the event is not publicly visible."],
  },
  {
    name: "lp.events.get_detail",
    purpose: "Returns bounded event detail sections by poster id.",
    arguments: [
      "poster_id: required string",
      "sections: optional array of event|poster|performers|venue|media|pulse_script|links",
    ],
    notes: [
      "Use sections to control payload size and only fetch what you need.",
    ],
  },
  {
    name: "lp.ingest.get_directives",
    purpose:
      "Returns the latest CLI submission contract, quality gates, and research prompt receipts.",
    arguments: ["No arguments."],
    notes: ["Call this before preparing or running `lp ingest` commands."],
  },
  {
    name: "lp.links.open",
    purpose: "Validates and normalizes a URL for safe user navigation.",
    arguments: ["url: required string"],
    notes: ["Pass a safe absolute URL. Relative paths are rejected."],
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
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"lp.search.events","arguments":{"query":"music","city":"Amsterdam","limit":5}}}'`,
  },
  {
    key: "directives",
    label: "Get directives",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"lp.ingest.get_directives","arguments":{}}}'`,
  },
];

export const WORKFLOW_SNIPPETS = [
  {
    heading: "Read-only event search",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"lp.search.events","arguments":{"query":"music","city":"Amsterdam","limit":5}}}'`,
  },
  {
    heading: "Inspect one event in more detail",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"lp.events.get_detail","arguments":{"poster_id":"<poster_id>","sections":["event","venue","links"]}}}'`,
  },
  {
    heading: "Submit an event via the CLI",
    code: `# 1) Authenticate the CLI once
lp login --token "$LP_TOKEN"

# 2) Pull the current ingestion directives from the CLI REST surface
lp directives

# 3) Submit a poster with source URLs and metadata
lp ingest ./poster.jpg \\
  --url https://example.com/event \\
  --city "Amsterdam" \\
  --ticket-url https://tickets.example.com/event

# 4) Poll run status
lp status <run_id>`,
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
      "Calls `lp.search.events` with `time_intent` + `timezone` to get compact event cards.",
      "Uses `poster_id` values to call `lp.events.get_summary` or `lp.events.get_detail` for richer context.",
      "Returns only the top candidates with clear links for user follow-up.",
    ],
    aftermath:
      "You get compact event cards and frontend URLs. The agent can then call `lp.events.get_summary` or `lp.events.get_detail` for any `poster_id` to enrich the shortlist.",
  },
  {
    heading: "Research first, then submit with the CLI",
    purpose:
      "Ask an AI Agent to use read-only MCP for context gathering, then hand you a ready-to-run CLI ingest command.",
    prompt: `Prepare a Local Pulse submission plan for https://example.com/event.
Use Local Pulse MCP only for read-only discovery and ingest directives.
Before suggesting a CLI command, run web search to collect better entity context:
- Find official event, venue, organizer, ticketing, and artist pages.
- Use Playwright when needed to navigate JS-heavy pages and discover canonical links.
- Find social profiles for key entities and add short factual notes about who they are.
- Prefer scrapeable canonical URLs (avoid shorteners, login-only pages, or blocked pages).

Then produce:
- the best source URLs to pass as repeated \`--url\` flags
- a \`lp ingest\` command with \`--ticket-url\`, \`--city\`, \`--title\`, \`--datetime\`, \`--venue\`, and \`--venue-city\` when those fields are supported by evidence
- a short rationale for every supplied field
- the exact follow-up command \`lp status <run_id>\` once a run id exists`,
    agentActions: [
      "Calls `lp.ingest.get_directives` to learn the current quality gates and submission contract.",
      "Uses `lp.search.events` and `lp.events.get_detail` to gather adjacent event context and compare naming, venue, and date patterns.",
      "Returns a ready-to-run `lp ingest ...` command instead of attempting any MCP write.",
    ],
    aftermath:
      "Submission and status polling happen through the CLI. MCP stays read-only, while the CLI talks to the production upload pipeline and ownership-scoped run-status endpoint.",
  },
];

export const ADVANCED_USE_CASE_SUMMARY =
  "If users connect Local Pulse MCP to personal AI agents, those agents can continuously discover events that match the user's interests and profile. Personalization can stay inside the user's own agent workflow instead of requiring Local Pulse to build centralized user-tracking recommender systems.";

export const ADVANCED_USE_CASE_POINTS = [
  "User-specific preference memory can remain local to the agent (favorite genres, recurring venues, artists, and timing preferences).",
  "The agent can proactively run `lp.search.events` and `lp.events.get_detail` on a schedule, then produce short curated digests for the user.",
  "The user controls what profile context is used, while Local Pulse focuses on high-quality public event data plus a separate authenticated CLI ingestion flow.",
] as const;

export const LIMIT_ROWS = [
  {
    parameter: "lp.search.events.limit",
    bound: "1-25",
    notes: "Maximum result count per request.",
  },
  {
    parameter: "lp.search.events.cursor",
    bound: "0-200",
    notes: "Requests beyond 200 return an empty page.",
  },
  {
    parameter: "lp.events.get_detail.sections",
    bound: "1-6",
    notes: "Use section filters to keep payloads bounded.",
  },
  {
    parameter: "lp.links.open.url",
    bound: "Safe absolute URL",
    notes: "Relative paths and unsafe targets are rejected.",
  },
  {
    parameter: "lp.search.events.timezone",
    bound: "Required when time_intent is set",
    notes: "Use an IANA timezone (for example Europe/Amsterdam).",
  },
] as const;

export const MESSAGE_ENVELOPE_EXAMPLE = `{
  "jsonrpc": "2.0",
  "id": 123,
  "method": "tools/call",
  "params": {
    "name": "lp.search.events",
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
  "The `lp` CLI uses `/api/cli/*` for reads and `/api/v1/*` for writes; it does not proxy through `/mcp`.",
  "Call `initialize` and `tools/list` before invoking tool methods.",
  "Read calls are public. Use `lp ingest` and `lp status` for authenticated submission and polling.",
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
  "Missing CLI token env var: run `lp login --token ...` or set `LP_TOKEN` before calling `lp ingest` or `lp status`.",
  "Endpoint mismatch: ensure client `url` points to the MCP endpoint exposed by your environment.",
  "If `initialize` returns `text/html`, your client is pointed at a webpage or retired host; use `/mcp` on the unified runtime (`https://localpulse.nl/mcp` or `https://staging.localpulse.nl/mcp`).",
  "If `lp status` returns `403`, verify the run belongs to the same account that created the token.",
  "Service unavailable: verify the website runtime is reachable from your client runtime network.",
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
      "No. The MCP surface is read-only. Use the `lp` CLI for authenticated event submission and run-status polling.",
  },
  {
    heading: "Can I use this server from Codex config?",
    answer:
      "Yes. Configure the read-only MCP endpoint with `url` in your MCP client config, then use the `lp` CLI separately when you need authenticated submission.",
  },
  {
    heading: "Why does `lp status` return forbidden or not found?",
    answer:
      "A `403` means the run belongs to a different authenticated principal. A `404` means the run id is unknown or no longer available.",
  },
] as const;

export const FAQ_ACCORDION_ITEMS = [
  {
    id: "faq-submit",
    question: "Can MCP submit events?",
    answer:
      "No. The MCP surface is read-only. Use the `lp` CLI for authenticated event submission and run-status polling.",
  },
  {
    id: "faq-config",
    question: "Can I use this server from Codex config?",
    answer:
      "Yes. Configure the read-only MCP endpoint with `url` in your MCP client config, then use the `lp` CLI separately when you need authenticated submission.",
  },
  {
    id: "faq-status",
    question: "Why does `lp status` return forbidden or not found?",
    answer:
      "A `403` means the run belongs to a different authenticated principal. A `404` means the run id is unknown or no longer available.",
  },
] as const;
