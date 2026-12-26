/**
 * MCP-specific devdocs copy and data.
 * `TOOL_DOCS` + `LIMIT_ROWS` derive directly from `MCP_TOOL_LIST` in `@localpulse/api-contracts`.
 */

import { MCP_TOOL_LIST, type McpToolSpec } from "@localpulse/api-contracts";
import { isNavSectionLink, type HowToRecipe, type NavItem } from "./types";

export const NAV_ITEMS: NavItem[] = [
  { id: "mcp-group-tutorial", label: "Tutorial", quadrant: "tutorial", groupHeader: true },
  { id: "mcp-tutorial-first-query", label: "Connect an MCP client", quadrant: "tutorial" },

  { id: "mcp-group-howto", label: "How-to", quadrant: "how-to", groupHeader: true },
  { id: "mcp-howto-filters", label: "List events by city and date", quadrant: "how-to" },
  { id: "mcp-howto-detail", label: "Fetch event detail efficiently", quadrant: "how-to" },
  { id: "mcp-howto-paginate", label: "Paginate large catalogs", quadrant: "how-to" },

  { id: "mcp-group-reference", label: "Reference", quadrant: "reference", groupHeader: true },
  { id: "mcp-ref-transport", label: "Transport & endpoint", quadrant: "reference" },
  { id: "mcp-ref-tools", label: "Tools", quadrant: "reference" },
  { id: "mcp-ref-limits", label: "Limits", quadrant: "reference" },
  { id: "mcp-ref-errors", label: "Error codes", quadrant: "reference" },

  { id: "mcp-group-explanation", label: "Explanation", quadrant: "explanation", groupHeader: true },
  { id: "mcp-explain-readonly", label: "Why MCP is read-only", quadrant: "explanation" },
  { id: "mcp-explain-clients", label: "Clients & config drop-ins", quadrant: "explanation" },
  { id: "mcp-explain-feeds", label: "JSON & iCalendar feeds", quadrant: "explanation" },
];

export const MCP_SECTION_ITEMS: NavItem[] = NAV_ITEMS.filter(isNavSectionLink);

export type ToolDoc = {
  readonly name: string;
  readonly purpose: string;
  readonly arguments: readonly string[];
  readonly notes: readonly string[];
  readonly sampleResponse: string;
};

function specToDoc(spec: McpToolSpec): ToolDoc {
  return {
    name: spec.name,
    purpose: spec.description,
    arguments: spec.argsDoc,
    notes: spec.notes,
    sampleResponse: spec.sampleResponse,
  };
}

export const TOOL_DOCS: readonly ToolDoc[] = MCP_TOOL_LIST.map(specToDoc);

export const TRANSPORT_FACTS = [
  "Endpoint: `https://localpulse.nl/mcp`.",
  "Transport: JSON-RPC 2.0 over Streamable HTTP.",
  "Auth: none. All catalog reads are public and read-only.",
  "Content-type: `application/json` on requests and responses.",
] as const;

export type LimitRow = {
  readonly parameter: string;
  readonly bound: string;
  readonly notes: string;
};

export const LIMIT_ROWS: readonly LimitRow[] = MCP_TOOL_LIST.flatMap(
  (spec) => spec.limits,
);

export const ERROR_POINTS = [
  "`-32601`: unknown method or unknown tool.",
  "`-32602`: invalid params or validation failure.",
  "`-32603`: internal server or tool execution failure.",
] as const;

export const STARTUP_CHECKLIST_POINTS = [
  "Endpoint mismatch: ensure client `url` points to `https://localpulse.nl/mcp`.",
  "If `initialize` returns `text/html`, your client is pointed at a webpage instead of `/mcp`.",
  "Service unavailable: verify `https://localpulse.nl` is reachable from your network.",
] as const;

export type TutorialStepDef = {
  title: string;
  body: string;
  code?: string;
  verify?: string;
};

export const TUTORIAL_FIRST_QUERY_STEPS: TutorialStepDef[] = [
  {
    title: "Point your MCP client at the endpoint",
    body: "Add a single entry to your MCP client config. No tokens and no keys are required.",
    code: `// Claude Desktop (claude_desktop_config.json)
{
  "mcpServers": {
    "localpulse": { "url": "https://localpulse.nl/mcp" }
  }
}`,
    verify: "Restart your MCP client. Local Pulse appears in the server list.",
  },
  {
    title: "Inspect the available tools",
    body: "Your client calls `tools/list` on startup and sees three read-only catalog tools: `localpulse.cities.list`, `localpulse.events.list`, and `localpulse.events.get_detail`.",
    verify: "Confirm those three tool names appear in your client.",
  },
  {
    title: "List cities and upcoming events",
    body: "Call `localpulse.cities.list` to see available cities and upcoming counts, then call `localpulse.events.list` with a `city`, optional `kind`, `free`, or date range.",
    verify: "Results return structured cards sorted by start time ascending, with up to 1,000 events per call.",
  },
  {
    title: "Inspect one event in full",
    body: "Pass a `poster_id` to `localpulse.events.get_detail` with the sections you need (`event`, `entities`, `media`, `links`).",
    verify: "Only the requested sections return, keeping payloads compact.",
  },
];

export const HOWTO_RECIPES: HowToRecipe[] = [
  {
    id: "mcp-howto-filters",
    title: "How to list events by city and date",
    goal: "Return upcoming events in a city scoped to a weekend or explicit ISO date window.",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{
    "jsonrpc":"2.0","id":1,"method":"tools/call",
    "params":{"name":"localpulse.events.list","arguments":{
      "city":"Amsterdam",
      "time_intent":"weekend",
      "timezone":"Europe/Amsterdam",
      "limit":200
    }}
  }'`,
    verify: "Pass `kind` (for example `concert`) or `free: true` to narrow the list further.",
  },
  {
    id: "mcp-howto-detail",
    title: "How to fetch event detail efficiently",
    goal: "Request only the sections you need via the `sections` filter.",
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{
    "jsonrpc":"2.0","id":1,"method":"tools/call",
    "params":{"name":"localpulse.events.get_detail","arguments":{
      "poster_id":"<poster_id>",
      "sections":["event","media","links"]
    }}
  }'`,
    verify: "Default sections are `event` and `links`; include `entities` or `media` only when needed.",
  },
  {
    id: "mcp-howto-paginate",
    title: "How to paginate large catalogs",
    goal: "Walk through an entire city catalog using `limit` (up to 1,000) and unbounded `offset`.",
    code: `# Page 1
... "arguments": { "city": "Amsterdam", "limit": 500, "offset": 0 } ...

# Page 2: pass back next_offset from the previous response
... "arguments": { "city": "Amsterdam", "limit": 500, "offset": 500 } ...`,
    verify: "Continue until `next_offset` is `null`.",
  },
];

export const EXPLAIN_READONLY_BODY = [
  "Local Pulse is a direct, structured local-events data catalog. The public MCP server is strictly read-only and requires no authentication.",
  "There is no opaque ranking or search layer: every call to `localpulse.events.list` queries the structured catalog directly with explicit filters (`city`, `date_from`, `date_to`, `time_intent`, `kind`, `free`) and deterministic chronological ordering.",
  "Because `limit` goes up to 1,000 items per call with unbounded `offset`, an agent can pull an entire city schedule in one or two tool calls and filter locally.",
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
    notes: "Restart Claude Desktop. Local Pulse appears in the tool list.",
  },
  {
    name: "Codex",
    format: "toml",
    code: `# ~/.codex/config.toml
[mcp_servers.localpulse]
url = "https://localpulse.nl/mcp"`,
    notes: "Reload Codex. Tools are namespaced as `localpulse.*`.",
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

export const EXPLAIN_FEEDS_BODY = [
  "Every city in the catalog also publishes direct static feeds without needing JSON-RPC:",
  "`https://localpulse.nl/catalog.json` lists all cities, counts, and feed URLs.",
  "`https://localpulse.nl/<city-slug>.json` returns the full structured upcoming event list for a city.",
  "`https://localpulse.nl/<city-slug>.ics` subscribes any calendar app directly to a city's upcoming events.",
] as const;
