/**
 * MCP-specific devdocs copy and data. The CLI side lives in `./cliContent.ts`
 * and is imported from `@localpulse/cli/docs`. Edit MCP text here; edit CLI
 * data in `packages/lp-cli/src/docs/`.
 */

import { commandsSupportingJson } from "@localpulse/cli/docs";

import type { NavItem, SnippetKey } from "./types";

const JSON_COMMAND_LIST = commandsSupportingJson()
  .filter((c) => c.id !== "root")
  .map((c) => `\`${c.id.replace(".", " ")}\``)
  .join(", ");

export const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview" },
  { id: "quickstart", label: "Quickstart" },
  { id: "tools", label: "Tools" },
  { id: "workflows", label: "Recipes" },
  { id: "faq", label: "FAQ" },
];

type ToolDoc = {
  name: string;
  purpose: string;
  arguments: string[];
  notes: string[];
};

type OverviewUsageExample = {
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
    aftermath: "MCP stays read-only. Submission goes through the CLI.",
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
    answer: `Yes. Pass \`--json\` to any command (${JSON_COMMAND_LIST}) for machine-parseable JSON output.`,
  },
] as const;
