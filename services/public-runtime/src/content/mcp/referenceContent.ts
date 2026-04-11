export const NAV_ITEMS = [
  { id: "overview", label: "Overview" },
  { id: "quickstart", label: "Quickstart" },
  { id: "tools", label: "Tools" },
  { id: "workflows", label: "Recipes" },
  { id: "faq", label: "FAQ" },
] as const;

export const CLI_NAV_ITEMS = [
  { id: "cli-install", label: "Install" },
  { id: "cli-auth", label: "Authentication" },
  { id: "cli-publish", label: "Publish" },
  { id: "cli-search", label: "Search" },
  { id: "cli-drafts", label: "Drafts" },
  { id: "cli-edit", label: "Edit" },
] as const;

export type NavItem = { id: string; label: string };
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

# 2) Publish an event from JSON + poster
localpulse publish event.json poster.jpg

# Or create a draft without publishing
localpulse drafts create event.json poster.jpg`,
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
      "Calls `localpulse.search.events` with `time_intent` + `timezone` to get matching events.",
      "Uses `poster_id` from results to call `localpulse.events.get_summary` or `localpulse.events.get_detail` for richer context.",
      "Returns the top candidates with Local Pulse URLs for user follow-up.",
    ],
    aftermath: "",
  },
  {
    heading: "Research + submit",
    purpose:
      "Ask an AI Agent to use read-only MCP for context gathering, then produce an EventDraftData JSON for CLI submission.",
    prompt: `Prepare a Local Pulse submission for https://example.com/event.
Use Local Pulse MCP for read-only discovery of existing events and venues.
Run web search to collect entity context:
- Find official event, venue, organizer, ticketing, and artist pages.
- Find social profiles for key entities and add short factual notes about who they are.
- Prefer scrapeable canonical URLs (avoid shorteners, login-only pages, or blocked pages).

Then produce:
- an EventDraftData JSON file with title, venue, datetimes, entities, pricing, tags, and description
- a \`localpulse publish event.json poster.jpg\` command
- a short rationale for every supplied field`,
    agentActions: [
      "Uses `localpulse.search.events` and `localpulse.events.get_detail` to gather adjacent event context and compare naming, venue, and date patterns.",
      "Builds an EventDraftData JSON with title, venue, entities (with bios, roles, social links), pricing, tags, and description.",
      "Returns a ready-to-run `localpulse publish event.json poster.jpg` command instead of attempting any MCP write.",
    ],
    aftermath:
      "MCP stays read-only. Submission goes through the CLI.",
  },
];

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

export const CLI_EXIT_CODES = [
  { code: "0", meaning: "Success" },
  { code: "1", meaning: "General or validation error" },
  { code: "2", meaning: "Authentication error (401/403)" },
  { code: "3", meaning: "Server error (5xx)" },
] as const;

export const STARTUP_CHECKLIST_POINTS = [
  "Missing CLI token: run `localpulse auth login --token ...` or set `LP_TOKEN` before calling `localpulse publish`.",
  "Endpoint mismatch: ensure client `url` points to `https://localpulse.nl/mcp`.",
  "If `initialize` returns `text/html`, your client is pointed at a webpage or retired host; use the production endpoint `https://localpulse.nl/mcp`.",
  "Service unavailable: verify the website runtime is reachable from your client network.",
] as const;

export const FAQ_ACCORDION_ITEMS = [
  {
    id: "faq-submit",
    question: "Can MCP submit events?",
    answer:
      "No. The MCP surface is read-only. Use the `localpulse` CLI for authenticated event submission.",
  },
  {
    id: "faq-config",
    question: "Can I use this server from Codex config?",
    answer:
      "Yes. Configure the read-only MCP endpoint with `url` in your MCP client config, then use the `localpulse` CLI separately when you need authenticated submission.",
  },
  {
    id: "faq-json",
    question: "Can I get structured output from the CLI?",
    answer:
      "Yes. Pass `--json` to any command (`search`, `publish`, `drafts list`, `drafts create`, `edit`, `auth login`, `auth status`, `auth logout`) for machine-parseable JSON output.",
  },
] as const;

// ---------------------------------------------------------------------------
// CLI documentation content
// ---------------------------------------------------------------------------

export const CLI_INSTALL_POINTS = [
  "Install via bunx (zero-install): `bunx @localpulse/cli --help`.",
  "Or install globally: `bun add -g @localpulse/cli` — then use `localpulse` directly.",
  "Run `localpulse --version` to check the installed version.",
  "Three environment variables are available: `LP_TOKEN` (override stored auth token), `LP_API_URL` (override API base URL, default `https://localpulse.nl`), and `XDG_CONFIG_HOME` (override config directory, default `~/.config`).",
] as const;

export const CLI_AUTH_POINTS = [
  "Create a CLI token on this page using the token setup button above.",
  "Run `localpulse auth login --token <token>` to store it. Without `--token`, the CLI prompts interactively. Pass `--api-url <url>` to override the API base URL.",
  "Tokens follow the format `lp_cli_<uuid>_<secret>` or `lp_mcp_<uuid>_<secret>` and are stored at `~/.config/localpulse/credentials.json`.",
  "Set `LP_TOKEN` as an environment variable to skip stored credentials (useful in CI).",
  "Run `localpulse auth status` to verify your token is valid and see which account is authenticated.",
  "Run `localpulse auth logout` to remove stored credentials.",
] as const;

export type CliPublishMode = {
  flag: string;
  label: string;
  description: string;
};

export const CLI_PUBLISH_MODES: CliPublishMode[] = [
  {
    flag: "(default)",
    label: "Publish",
    description:
      "Validates, audits, uploads media, and publishes the event in one step.",
  },
  {
    flag: "--force",
    label: "Skip audit",
    description:
      "Bypasses the quality audit. Use when the audit flags optional fields you intentionally omitted.",
  },
  {
    flag: "--dry-run",
    label: "Validate",
    description:
      "Runs schema validation and quality audit locally without uploading anything.",
  },
];

export type CliEventJsonSection = {
  name: string;
  fields: string[];
};

export const CLI_EVENT_JSON_SECTIONS: CliEventJsonSection[] = [
  {
    name: "Core (required)",
    fields: [
      "title — event name (1-200 chars)",
      "venue_name — venue name (1-200 chars)",
      'event_datetime_ranges[] — at least one {start, stop?} with ISO 8601 datetimes',
    ],
  },
  {
    name: "Discovery",
    fields: [
      "venue_city — city where the venue is located",
      "event_type — concert, club night, festival, exhibition, market, etc.",
      "tags[] — free-text tags for discoverability (e.g., techno, jazz, food)",
    ],
  },
  {
    name: "Content",
    fields: [
      "description — short event summary (max 1000 chars)",
      "description_paragraphs[] — detailed body text (up to 10 paragraphs)",
      "performers[] — artist/performer names",
      "lineup_text — formatted lineup text",
    ],
  },
  {
    name: "Pricing & tickets",
    fields: [
      "pricing — {free: boolean, amount?: number, currency?: string}",
      "ticketing_url — direct link to buy tickets",
    ],
  },
  {
    name: "Entities",
    fields: [
      "entities[] — structured artist/person data with name, entity_type, description, event_role, links[] ({type, url})",
    ],
  },
  {
    name: "Embeds & status",
    fields: [
      'embed_urls[] — up to 3 embeds with {url, platform} where platform is "spotify", "soundcloud", or "youtube"',
      "is_cancelled, is_sold_out, is_postponed — boolean status flags",
    ],
  },
];

export const CLI_PUBLISH_QUALITY_TIPS = [
  "Include all performers as separate entities with description, event_role, and links[] ({type, url}).",
  "Add venue_city — events without a city cannot be routed or discovered.",
  "Include pricing info — users expect to know the cost. Set {free: true} or {amount: 25, currency: 'EUR'}.",
  "Add at least one tag for discoverability.",
  "Include a description or description_paragraphs — event pages need body text.",
  "For paid events, always include a ticketing_url.",
] as const;

// ---------------------------------------------------------------------------
// Research quality audit — hard gate before upload
// ---------------------------------------------------------------------------

export type CliAuditCheck = {
  section: string;
  required: string;
  checks: string;
};

export const CLI_AUDIT_CHECKS: CliAuditCheck[] = [
  {
    section: "Core fields",
    required: "`title`, `venue_name`, `event_datetime_ranges`",
    checks:
      "Title and venue must be non-trivial (not placeholders). Datetimes must be in the future.",
  },
  {
    section: "Discovery",
    required: "`venue_city`, `event_type`, `tags`",
    checks: "All recommended for routing and discoverability.",
  },
  {
    section: "Content",
    required: "`description` or `description_paragraphs`",
    checks: "At least one body text source for the event page.",
  },
  {
    section: "Pricing",
    required: "`pricing`",
    checks:
      "If not free, must include `amount` + `currency` + `ticketing_url`.",
  },
  {
    section: "Lineup",
    required: "`performers` or `entities`",
    checks: "At least one. Entities are audited for `description`, `event_role`, and `links`.",
  },
];

export const CLI_AUDIT_DESCRIPTION =
  "Before uploading, the CLI runs a quality audit. For `publish`, audit failures block (exit code 1) unless `--force` is used. For `drafts create`, findings print as warnings but never block. Each finding includes the field path, what's missing, and a concrete action to fix it.";

export const CLI_AUDIT_EXAMPLE = `  venue_city
    No venue city provided.
    -> Set venue_city to the city where the venue is located.

  entities[0].links
    entities[0] ('DJ Nobu') has no links.
    -> Add links for DJ Nobu (e.g., [{"type": "instagram", "url": "..."}, {"type": "website", "url": "..."}]).`;

export const CLI_AUDIT_JSON_NOTE =
  'With `--json`, audit findings return `{ "audit_pass": false, "findings": [...] }` so agents can parse and fix findings programmatically.';

export const CLI_PUBLISH_FLAGS = [
  { flag: "--dry-run", description: "Validate and audit locally without uploading" },
  { flag: "--force", description: "Bypass the quality audit" },
  { flag: "--json", description: "Output structured JSON to stdout" },
] as const;

export const CLI_PUBLISH_MEDIA_TYPES = [
  "Images: `.jpg`, `.jpeg`, `.png`, `.webp`",
  "Videos: `.mp4`, `.mov`, `.m4v`, `.webm`",
] as const;

export const CLI_PUBLISH_EXAMPLES = {
  publish: `localpulse publish event.json poster.jpg`,
  extras: `localpulse publish event.json poster.jpg flyer.png clip.mp4`,
  force: `localpulse publish event.json poster.jpg --force`,
  dryRun: `localpulse publish event.json poster.jpg --dry-run`,
  json: `localpulse publish event.json poster.jpg --json`,
  pipe: `cat event.json | localpulse publish - poster.jpg`,
} as const;

export const CLI_SEARCH_POINTS = [
  "Usage: `localpulse search <query>` — returns upcoming events by default.",
  "`--city <text>` — filter results by city.",
  "`--date today|weekend|upcoming` — filter by time intent (default: upcoming).",
  "`--tz <timezone>` — IANA timezone, required when using `--date`.",
  "`--all` — include past events (overrides the default upcoming filter).",
  "`--json` — output structured JSON for programmatic use.",
  "`--limit <n>` — results per page (1-25, default 10).",
  "`--cursor <n>` — pagination offset for additional pages.",
] as const;

export const CLI_SEARCH_EXAMPLE = `localpulse search "techno amsterdam" --city Amsterdam --date weekend --tz Europe/Amsterdam`;

// ---------------------------------------------------------------------------
// CLI Drafts documentation content
// ---------------------------------------------------------------------------

export const CLI_DRAFTS_POINTS = [
  "Usage: `localpulse drafts list` — list your event submission drafts and their status.",
  "Usage: `localpulse drafts create <event.json> <poster.jpg>` — create a draft without publishing.",
  "`drafts list --status <uploading|ready|failed>` — filter drafts by status.",
  "`drafts list --json` — output structured JSON with draft details and status counts.",
  "`drafts create` uploads media and sets the draft to \"ready\" status. Audit warnings print but don't block.",
  "Each draft shows its ID, status, last updated time, event title (if set), and a link to the web editor.",
] as const;

export const CLI_DRAFTS_EXAMPLE = `# List drafts
localpulse drafts list --status ready --json

# Create a draft without publishing
localpulse drafts create event.json poster.jpg`;

// ---------------------------------------------------------------------------
// CLI Edit documentation content
// ---------------------------------------------------------------------------

export const CLI_EDIT_POINTS = [
  "Usage: `localpulse edit <poster_id>` — view all editable fields for a published event.",
  "`--set key=value` — update one or more fields. Repeat for multiple fields.",
  "Values are auto-parsed: `true`/`false` as boolean, `null` as null, `[...]`/`{...}` as JSON, everything else as string.",
  "`--json` — output structured JSON for programmatic use.",
  "All edit operations require a CLI token with `write` scope.",
] as const;

export type CliEditField = {
  field: string;
  type: string;
  constraint: string;
};

export const CLI_EDIT_EVENT_FIELDS: CliEditField[] = [
  { field: "title", type: "string", constraint: "1-500 chars" },
  { field: "description", type: "string", constraint: "max 5000 chars" },
  { field: "event_datetime", type: "ISO 8601", constraint: "with timezone" },
  { field: "event_datetimes", type: "string[]", constraint: "start + optional end" },
  { field: "location", type: "string", constraint: "max 500 chars" },
  { field: "ticketing_url", type: "string", constraint: "max 2000 chars" },
  { field: "pricing", type: "object", constraint: "{type, min, max, currency, details}" },
  { field: "is_cancelled", type: "boolean", constraint: "" },
  { field: "is_sold_out", type: "boolean", constraint: "" },
  { field: "is_postponed", type: "boolean", constraint: "" },
  { field: "tags", type: "string[]", constraint: "" },
  { field: "event_type", type: "string", constraint: "max 100 chars" },
  { field: "venue_city", type: "string", constraint: "max 200 chars" },
  { field: "lineup_text", type: "string", constraint: "max 5000 chars" },
  { field: "embed_urls", type: "object[]", constraint: "[{url, platform, context?}]" },
  { field: "entities", type: "object[]", constraint: "managed via webapp or API (POST/PATCH/DELETE /api/events/{id}/entities)" },
];

export const CLI_EDIT_EXAMPLES = {
  editable: `# View editable fields
localpulse edit <poster_id>`,
  patchEvent: `# Update event title
localpulse edit <poster_id> --set title="Updated Title"

# Mark as sold out
localpulse edit <poster_id> --set is_sold_out=true

# Update multiple fields at once
localpulse edit <poster_id> --set title="New Name" --set is_cancelled=false

# Set tags (JSON array)
localpulse edit <poster_id> --set 'tags=["techno","house"]'`,
} as const;

// ---------------------------------------------------------------------------
// Agent-readable reference builder — single source for the "Copy Reference"
// button and the hidden DOM <pre>. Assembled from the same data the page
// renders so it can never drift.
// ---------------------------------------------------------------------------

function stripBackticks(s: string): string {
  return s.replace(/`/g, "");
}

export function buildAgentReference(serverUrl: string): string {
  const toolLines = TOOL_DOCS.map(t =>
    `${t.name}\n  ${t.purpose}\n  Args: ${t.arguments.join(", ")}\n  ${t.notes.join(". ")}`,
  ).join("\n\n");

  const publishFlags = CLI_PUBLISH_FLAGS.map(f => `  ${f.flag}  ${f.description}`).join("\n");

  const editFields = CLI_EDIT_EVENT_FIELDS.map(f =>
    `  ${f.field}: ${f.type}${f.constraint ? ` (${f.constraint})` : ""}`,
  ).join("\n");

  const eventSchema = CLI_EVENT_JSON_SECTIONS.map(s =>
    `  ${s.name}:\n${s.fields.map(f => `    ${stripBackticks(f)}`).join("\n")}`,
  ).join("\n");

  const auditChecks = CLI_AUDIT_CHECKS.map(c =>
    `  ${c.section}: required ${stripBackticks(c.required)} — ${stripBackticks(c.checks)}`,
  ).join("\n");

  return `Local Pulse Developer Reference

MCP Endpoint: ${serverUrl}
Transport: JSON-RPC over Streamable HTTP
Auth: Public read-only (no token needed for MCP)

Tools:
${toolLines}

CLI: localpulse

  Publish:
    localpulse publish <event.json> <poster.jpg> [extra1] [extra2]
${publishFlags}

  Drafts:
    localpulse drafts list [--status <uploading|ready|failed>] [--json]
    localpulse drafts create <event.json> <poster.jpg> [--dry-run] [--force] [--json]

  Search:
    localpulse search <query> [--city] [--date today|weekend|upcoming] [--tz] [--all] [--json]

  Edit:
    localpulse edit <poster_id>  View editable fields
    localpulse edit <poster_id> --set key=value  Update fields (repeatable)

  Auth:
    localpulse auth login --token <token>
    localpulse auth status
    localpulse auth logout

  Config:
    localpulse config
    localpulse config set api-url <url>
    localpulse config reset

Event JSON schema (EventDraftData):
${eventSchema}

Quality audit (blocks publish unless --force; warns on drafts create):
${auditChecks}

Editable fields (localpulse edit --set):
${editFields}

Auth:
  Token format: lp_cli_<uuid>_<secret> or lp_mcp_<uuid>_<secret>
  Credentials: ~/.config/localpulse/credentials.json
  Env vars: LP_TOKEN (auth override), LP_API_URL (endpoint override)

Exit codes: 0=success, 1=validation/general error, 2=auth error, 3=server error
All commands accept --json for structured output.`;
}
