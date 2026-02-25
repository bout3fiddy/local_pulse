export const NAV_ITEMS = [
  { id: 'overview', label: 'Overview' },
  { id: 'quickstart', label: 'Quickstart' },
  { id: 'auth', label: 'Authentication' },
  { id: 'transport', label: 'Transport Protocol' },
  { id: 'tools', label: 'Tool Reference' },
  { id: 'workflows', label: 'Workflow Recipes' },
  { id: 'limits', label: 'Limits & Constraints' },
  { id: 'errors', label: 'Errors & Troubleshooting' },
  { id: 'security', label: 'Security Model' },
  { id: 'faq', label: 'FAQ' },
] as const;

export type NavSectionId = (typeof NAV_ITEMS)[number]['id'];
export type SnippetKey = 'initialize' | 'tools-list' | 'search' | 'write';
export type CodeLang = 'bash' | 'json' | 'text' | 'yaml';

export type ToolDoc = {
  name: string;
  auth: 'none' | 'write-token';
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
    topic: 'Transport',
    detail: 'JSON-RPC over Streamable HTTP at /mcp.',
  },
  {
    topic: 'Read tools',
    detail: 'Public access for discovery tools.',
  },
  {
    topic: 'Write tools',
    detail: 'Bearer token required via LOCAL_PULSE_MCP_TOKEN.',
  },
  {
    topic: 'Write scope',
    detail: 'All write operations are ownership-restricted to the authenticated principal.',
  },
  {
    topic: 'Publish path',
    detail:
      'Final publish is intentionally manual in the website UI so the user can review and explicitly confirm before going live.',
  },
] as const;

export const TOOL_DOCS: ToolDoc[] = [
  {
    name: 'lp.capabilities.get',
    auth: 'none',
    purpose: 'Returns MCP version, tool groups, and auth model.',
    arguments: ['No arguments.'],
    notes: ['Use this first to discover current server capabilities.'],
  },
  {
    name: 'lp.search.events',
    auth: 'none',
    purpose: 'Searches public events with compact cards and frontend URLs.',
    arguments: [
      'query: string (max 200)',
      'city: optional string',
      'time_intent: optional today|weekend',
      'timezone: optional IANA timezone (required when time_intent is used)',
      'limit: 1-25',
      'cursor: 0-200',
    ],
    notes: ['If cursor >= max window, results are empty by design.'],
  },
  {
    name: 'lp.events.get_summary',
    auth: 'none',
    purpose: 'Returns compact event summary by poster id.',
    arguments: ['poster_id: required string'],
    notes: ['Returns 404 if event is not publicly visible.'],
  },
  {
    name: 'lp.events.get_detail',
    auth: 'none',
    purpose: 'Returns bounded event detail sections by poster id.',
    arguments: [
      'poster_id: required string',
      'sections: optional array of event|poster|performers|venue|media|pulse_script|links',
    ],
    notes: ['Use sections to control payload size and only fetch what you need.'],
  },
  {
    name: 'lp.links.open',
    auth: 'none',
    purpose: 'Validates and normalizes a URL for safe user navigation.',
    arguments: ['url: required string'],
    notes: ['Relative paths are resolved against the website base URL.'],
  },
  {
    name: 'lp.drafts.list',
    auth: 'write-token',
    purpose: 'Lists caller-owned drafts with editor URLs.',
    arguments: ['limit: 1-50', 'cursor: 0-500'],
    notes: ['Ownership is enforced by authenticated principal.'],
  },
  {
    name: 'lp.drafts.create_from_input',
    auth: 'write-token',
    purpose: 'Creates a caller-owned draft from text inputs.',
    arguments: [
      'urls: optional list of source URLs',
      'ticket_url: optional URL',
      'location_hint: optional text',
      'extra_context: optional text',
      'status: uploading|processing|ready|failed',
      'error_message: optional text',
      'metadata: optional object',
    ],
    notes: ['Returns both draft payload and editor_url.'],
  },
  {
    name: 'lp.drafts.update',
    auth: 'write-token',
    purpose: 'Updates a caller-owned draft.',
    arguments: [
      'draft_id: required UUID string',
      'Any subset of urls/ticket_url/location_hint/extra_context/status/error_message/metadata',
    ],
    notes: ['At least one update field must be provided.'],
  },
  {
    name: 'lp.media.create_upload_session',
    auth: 'write-token',
    purpose: 'Creates short-lived signed upload session for draft media.',
    arguments: [
      'draft_id: required UUID string',
      'media_type: image|video',
      'content_type: required MIME string',
      'size_bytes: 1-52,428,800',
      'filename/checksum_sha256/sort_order/is_primary: optional',
    ],
    notes: ['Returns upload_handle and signed upload_url.'],
  },
  {
    name: 'lp.media.commit_upload',
    auth: 'write-token',
    purpose: 'Validates uploaded object against session and marks it committed.',
    arguments: [
      'upload_handle: required (lp_upload_<uuid>)',
      'actual_size_bytes/actual_content_type/checksum_sha256: optional verification hints',
    ],
    notes: ['Returns media_handle (lp_media_<uuid>) when commit succeeds.'],
  },
  {
    name: 'lp.drafts.attach_media',
    auth: 'write-token',
    purpose: 'Attaches committed media to a caller-owned draft.',
    arguments: [
      'draft_id: required UUID string',
      'media_handle: required (lp_media_<uuid>)',
      'sort_order/is_primary: optional overrides',
    ],
    notes: ['Media handle must be in committed state and belong to same draft.'],
  },
  {
    name: 'lp.drafts.save',
    auth: 'write-token',
    purpose: 'Persists draft status and metadata.',
    arguments: [
      'draft_id: required UUID string',
      'status/error_message/metadata: optional',
      'publish: optional boolean (must remain false in v1)',
    ],
    notes: [
      'Publish is intentionally rejected in MCP v1. Final publish is manual in the website UI after user review and confirmation.',
    ],
  },
];

export const QUICKSTART_SNIPPETS: { key: SnippetKey; label: string; code: string }[] = [
  {
    key: 'initialize',
    label: 'Initialize',
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'`,
  },
  {
    key: 'tools-list',
    label: 'List tools',
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'`,
  },
  {
    key: 'search',
    label: 'Search (read)',
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"lp.search.events","arguments":{"query":"music","city":"Amsterdam","limit":5}}}'`,
  },
  {
    key: 'write',
    label: 'Create draft (write)',
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -H "Authorization: Bearer $LOCAL_PULSE_MCP_TOKEN" \\
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"lp.drafts.create_from_input","arguments":{"urls":["https://example.com/event"],"location_hint":"city center","status":"uploading"}}}'`,
  },
];

export const WORKFLOW_SNIPPETS = [
  {
    heading: 'Read-only event search',
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"lp.search.events","arguments":{"query":"music","city":"Amsterdam","limit":5}}}'`,
  },
  {
    heading: 'Create a draft (write)',
    code: `curl -s "$LOCAL_PULSE_MCP_URL" \\
  -H 'content-type: application/json' \\
  -H "Authorization: Bearer $LOCAL_PULSE_MCP_TOKEN" \\
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"lp.drafts.create_from_input","arguments":{"urls":["https://example.com/event"],"location_hint":"city center","status":"uploading"}}}'`,
  },
  {
    heading: 'Media upload flow (write)',
    code: `# 1) Create upload session
tools/call: lp.media.create_upload_session

# 2) PUT file bytes to upload_url returned by step 1
curl -X PUT "$UPLOAD_URL" --data-binary @poster.jpg

# 3) Commit upload and get media_handle
tools/call: lp.media.commit_upload

# 4) Attach media to draft
tools/call: lp.drafts.attach_media`,
  },
] as const;

export const OVERVIEW_USAGE_EXAMPLES: OverviewUsageExample[] = [
  {
    heading: 'Search events',
    purpose: 'Ask an AI Agent to discover public events for you.',
    prompt: `Use Local Pulse MCP to find 3 jazz events in Amsterdam this weekend.
Return a shortlist with title, date/time, venue, and Local Pulse URL.
Then fetch one deeper detail view per shortlisted event and summarize each in one line.`,
    agentActions: [
      'Calls `lp.search.events` with `time_intent` + `timezone` to get compact event cards.',
      'Uses `poster_id` values to call `lp.events.get_summary` or `lp.events.get_detail` for richer context.',
      'Returns only the top candidates with clear links for user follow-up.',
    ],
    aftermath:
      'You get compact event cards and frontend URLs. The agent can then call lp.events.get_summary or lp.events.get_detail for any poster_id to enrich the shortlist.',
  },
  {
    heading: 'Ingest an event draft',
    purpose: 'Ask an AI Agent to research first, then ingest with high-quality draft inputs.',
    prompt: `Ingest this event into my Local Pulse drafts from https://example.com/event.
Before MCP writes, run web search to collect better entity context:
- Find official event, venue, organizer, ticketing, and artist pages.
- Use Playwright when needed to navigate JS-heavy pages and discover canonical links.
- Find social profiles for key entities and add short factual notes about who they are.
- Prefer scrapeable canonical URLs (avoid shorteners, login-only pages, or blocked pages).

Then prepare MCP draft input with strong sources:
- urls: best source pages
- ticket_url: primary ticket page
- location_hint: normalized city/area
- extra_context: short event snippet (what the event is, key times/schedule, ticket prices or price range, and other notable details) + concise entity notes + source attribution

After drafting, run MCP ingest to completion and report status, blockers, and warnings.`,
    agentActions: [
      'Creates draft input via `lp.drafts.create_from_input` and updates it via `lp.drafts.update` if better sources are found.',
      'Attaches event-relevant media using `lp.media.create_upload_session` -> `lp.media.commit_upload` -> `lp.drafts.attach_media`.',
      'Applies and monitors ingest via `lp.ingest.get_directives`, `lp.ingest.apply_draft`, and `lp.ingest.get_run_status`.',
    ],
    aftermath:
      'Ingestion runs asynchronously. Media and metadata are validated, records are persisted, and the draft becomes ready or failed with diagnostics. Final publish is intentionally manual: the user reviews the draft and explicitly confirms in the website UI before going live.',
  },
];

export const ADVANCED_USE_CASE_SUMMARY =
  "If users connect Local Pulse MCP to personal AI Agents, those agents can continuously discover events that match the user's interests and profile. Personalization can stay inside the user's own agent workflow, instead of requiring Local Pulse to build centralized user-tracking recommender systems.";

export const ADVANCED_USE_CASE_POINTS = [
  'User-specific preference memory can remain local to the agent (favorite genres, recurring venues, artists, and timing preferences).',
  'The agent can proactively run `lp.search.events` and `lp.events.get_detail` on a schedule, then produce short curated digests for the user.',
  'The user controls what profile context is used, while Local Pulse focuses on high-quality event data and ingestion primitives.',
] as const;

export const LIMIT_ROWS = [
  {
    parameter: 'lp.search.events.limit',
    bound: '1-25',
    notes: 'Maximum result count per request.',
  },
  {
    parameter: 'lp.search.events.cursor',
    bound: '0-200',
    notes: 'Requests beyond 200 return an empty page.',
  },
  {
    parameter: 'lp.drafts.list.limit',
    bound: '1-50',
    notes: 'Caller-owned drafts only.',
  },
  {
    parameter: 'lp.drafts.list.cursor',
    bound: '0-500',
    notes: 'Pagination window for draft listing.',
  },
  {
    parameter: 'lp.events.get_detail.sections',
    bound: '1-6',
    notes: 'Use section filters to keep payloads bounded.',
  },
  {
    parameter: 'lp.media.create_upload_session.size_bytes',
    bound: '1-52,428,800',
    notes: 'Upload payload bytes per media object.',
  },
  {
    parameter: 'lp.media.create_upload_session.ttl',
    bound: '900s',
    notes: 'Signed upload URL expiration time.',
  },
  {
    parameter: 'lp.search.events.timezone',
    bound: 'Required when time_intent is set',
    notes: 'Use an IANA timezone (for example Europe/Amsterdam).',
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
  'Write scope uses bearer tokens formatted as `lp_mcp_<token_id>_<secret>`.',
  'Write scope name is `write`.',
  'Token TTL is 30 days.',
  'Max active tokens per user is 1.',
  'Token metadata can be listed, but plaintext token values are shown only at creation time.',
] as const;

export const TRANSPORT_POINTS = (deploymentLabel: string, serverUrl: string): string[] => [
  `Deployment: \`${deploymentLabel}\``,
  `Endpoint: \`${serverUrl}\``,
  'JSON-RPC version: `2.0`',
  'Request methods: `initialize`, `tools/list`, `tools/call`',
  'Notification methods like `notifications/initialized` are accepted.',
  '`ping` returns an empty result object.',
];

export const QUICKSTART_SETUP_POINTS = (deploymentLabel: string, serverUrl: string): string[] => [
  `Deployment detected: ${deploymentLabel}. Set the MCP endpoint to \`${serverUrl}\`.`,
  'Export environment variables (the URL variable is optional if your MCP client config already hardcodes the endpoint).',
  'Call `initialize` and `tools/list` before invoking tool methods.',
  'Read calls are public. Write calls must include bearer token auth.',
];

export const ERROR_POINTS = [
  '`-32001`: authentication required or invalid token.',
  '`-32003`: forbidden operation (for example publish via MCP).',
  '`-32004`: entity not found (event/draft/upload handle/media handle).',
  '`-32601`: unknown method or unknown tool.',
  '`-32602`: invalid params (schema/constraint mismatch).',
  '`-32603`: internal server/tool execution failure.',
] as const;

export const STARTUP_CHECKLIST_POINTS = [
  'Missing token env var in client config: export it before launching the MCP client.',
  'Endpoint mismatch: ensure client `url` points to the MCP endpoint exposed by your environment.',
  'If `initialize` returns `text/html`, your client is pointed at a webpage or retired host; use `/mcp` on the unified runtime (`https://localpulse.nl/mcp` or `https://staging.localpulse.nl/mcp`).',
  'Service unavailable: verify the MCP service is running and reachable from your client runtime network.',
] as const;

export const SECURITY_POINTS = [
  'Read tools are intentionally unauthenticated for discovery flows.',
  'Write tools require bearer token with explicit write scope.',
  'Token secret is hashed server-side; only hash is stored.',
  'Draft/media writes are ownership-scoped to authenticated principal.',
  'Publish path remains website-only in MCP v1 and is intentionally manual for user review and confirmation.',
] as const;

export const FAQ_DOC_POINTS = [
  {
    heading: 'Can I publish from MCP?',
    answer:
      'No. MCP v1 rejects publish intent by design. Final publish is intentionally manual so users can review prepared drafts and explicitly confirm in the website UI.',
  },
  {
    heading: 'Can I use this server from Codex config?',
    answer: 'Yes. Configure `url` and `bearer_token_env_var` in MCP client config.',
  },
  {
    heading: 'Can MCP read unpublished draft events?',
    answer:
      'Event detail tools read public events. Unpublished drafts are accessible via draft tools only to the authenticated owner.',
  },
] as const;

export const FAQ_ACCORDION_ITEMS = [
  {
    id: 'faq-publish',
    question: 'Can I publish from MCP?',
    answer:
      'No. MCP v1 rejects publish intent by design. Final publish is intentionally manual so you can review the prepared draft and explicitly confirm in the website UI.',
  },
  {
    id: 'faq-config',
    question: 'Can I use this server from Codex config?',
    answer: 'Yes. Configure `url` and `bearer_token_env_var` in MCP client config.',
  },
  {
    id: 'faq-detail',
    question: 'Why does detail fetch return not found?',
    answer:
      'Event detail tools read public events. Unpublished drafts are accessible through write draft tools, not public event detail endpoints.',
  },
] as const;
