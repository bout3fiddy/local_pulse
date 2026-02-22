import {
  createEffect,
  createMemo,
  createResource,
  createSignal,
  For,
  onCleanup,
  Show,
  Suspense,
  type JSX,
} from 'solid-js';
import { codeToHtml } from 'shiki';
import { createMcpToken, listMcpTokens, revokeMcpToken, type MCPTokenRecord } from '@/lib/api/mcp';
import { ApiError } from '@/lib/api/client';
import { useAuth } from '@/stores/auth';
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/solidui/accordion';
import { Badge } from '@/components/solidui/badge';
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbSeparator,
} from '@/components/solidui/breadcrumb';
import { Button } from '@/components/solidui/button';
import { Callout, CalloutContent, CalloutTitle } from '@/components/solidui/callout';
import { Card, CardContent } from '@/components/solidui/card';
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/solidui/collapsible';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/solidui/table';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/solidui/tabs';
import { showToast } from '@/components/solidui/toast';
import ModalShell from '@/components/ui/ModalShell';
import { Header, Footer } from '@/components/layout';
import { copyWithToast } from '@/lib/clipboard/copyWithToast';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';

const NAV_ITEMS = [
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

type McpDeploymentEnvironment = 'local' | 'staging' | 'production' | 'custom';
type McpDeploymentInfo = {
  environment: McpDeploymentEnvironment;
  label: string;
  endpoint: string;
};

const PRODUCTION_MCP_HOST = 'localpulse.nl';
const PRODUCTION_MCP_ENDPOINT = `https://${PRODUCTION_MCP_HOST}/mcp`;
const MCP_TOKEN_LOCAL_STORAGE_KEY = 'lp_mcp_token_value';

const normalizeOrigin = (origin: string): string => origin.replace(/\/+$/, '');

export const resolveMcpDeployment = (origin: string, hostname: string): McpDeploymentInfo => {
  const normalizedOrigin = normalizeOrigin(origin);
  const normalizedHost = hostname.toLowerCase();
  const endpointFromOrigin = `${normalizedOrigin}/mcp`;

  const isLocalHost =
    normalizedHost === 'localhost' ||
    normalizedHost === '127.0.0.1' ||
    normalizedHost === '::1' ||
    normalizedHost === '[::1]' ||
    normalizedHost === 'host.docker.internal' ||
    normalizedHost.endsWith('.local');
  if (isLocalHost) {
    return { environment: 'local', label: 'Local', endpoint: endpointFromOrigin };
  }

  const isStagingHost =
    normalizedHost === 'staging.localpulse.nl' ||
    normalizedHost.startsWith('staging.') ||
    normalizedHost.includes('.staging.') ||
    normalizedHost.includes('-staging');
  if (isStagingHost) {
    return { environment: 'staging', label: 'Staging', endpoint: endpointFromOrigin };
  }

  const isProductionHost =
    normalizedHost === PRODUCTION_MCP_HOST || normalizedHost === `www.${PRODUCTION_MCP_HOST}`;
  if (isProductionHost) {
    return { environment: 'production', label: 'Production', endpoint: PRODUCTION_MCP_ENDPOINT };
  }

  return { environment: 'custom', label: 'Custom', endpoint: endpointFromOrigin };
};

type NavSectionId = (typeof NAV_ITEMS)[number]['id'];
const NAV_SCROLL_OFFSET = 176;

const isNavSectionId = (value: string): value is NavSectionId =>
  NAV_ITEMS.some((item) => item.id === value);

type NavSectionSnapshot = {
  id: NavSectionId;
  offsetTop: number;
  isVisible: boolean;
};

export const resolveActiveNavSection = (
  sectionIds: readonly NavSectionId[],
  sections: readonly NavSectionSnapshot[],
  scrollY: number,
  innerHeight: number,
  documentHeight: number,
  hash: string,
): NavSectionId => {
  const scrollPosition = scrollY + NAV_SCROLL_OFFSET;
  let current: NavSectionId = sectionIds[0];

  for (const section of sections) {
    if (section.offsetTop <= scrollPosition) {
      current = section.id;
      continue;
    }
    break;
  }

  const atBottom = innerHeight + Math.ceil(scrollY) >= documentHeight - 2;
  if (!atBottom) return current;

  const hashId = hash.replace('#', '');
  if (isNavSectionId(hashId)) {
    const hashSection = sections.find((section) => section.id === hashId);
    if (hashSection?.isVisible) {
      return hashId;
    }
  }

  return sectionIds[sectionIds.length - 1];
};

const OVERVIEW_AT_A_GLANCE = [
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

type ToolDoc = {
  name: string;
  auth: 'none' | 'write-token';
  purpose: string;
  arguments: string[];
  notes: string[];
};

const asYamlList = (items: string[]): string => items.map((item) => `- ${item}`).join('\n');

const inlineCodeFromTicks = (text: string): JSX.Element => {
  const segments = text.split(/`([^`]+)`/g);
  return (
    <>
      {segments.map((segment, index) => (index % 2 === 1 ? <code>{segment}</code> : segment))}
    </>
  );
};

const TOOL_DOCS: ToolDoc[] = [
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

type SnippetKey = 'initialize' | 'tools-list' | 'search' | 'write';
type CodeLang = 'bash' | 'json' | 'text' | 'yaml';

const QUICKSTART_SNIPPETS: { key: SnippetKey; label: string; code: string }[] = [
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

const WORKFLOW_SNIPPETS = [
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

type OverviewUsageExample = {
  heading: string;
  purpose: string;
  prompt: string;
  agentActions: string[];
  aftermath: string;
};

const OVERVIEW_USAGE_EXAMPLES: OverviewUsageExample[] = [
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

const ADVANCED_USE_CASE_SUMMARY =
  "If users connect Local Pulse MCP to personal AI Agents, those agents can continuously discover events that match the user's interests and profile. Personalization can stay inside the user's own agent workflow, instead of requiring Local Pulse to build centralized user-tracking recommender systems.";

const ADVANCED_USE_CASE_POINTS = [
  'User-specific preference memory can remain local to the agent (favorite genres, recurring venues, artists, and timing preferences).',
  'The agent can proactively run `lp.search.events` and `lp.events.get_detail` on a schedule, then produce short curated digests for the user.',
  'The user controls what profile context is used, while Local Pulse focuses on high-quality event data and ingestion primitives.',
] as const;

const LIMIT_ROWS = [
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

const MESSAGE_ENVELOPE_EXAMPLE = `{
  "jsonrpc": "2.0",
  "id": 123,
  "method": "tools/call",
  "params": {
    "name": "lp.search.events",
    "arguments": {"query": "music"}
  }
}`;

function MCPConnect() {
  const { session, isAuthenticated } = useAuth();
  const [activeSection, setActiveSection] = createSignal<NavSectionId>(NAV_ITEMS[0].id);
  const [tokens, setTokens] = createSignal<MCPTokenRecord[]>([]);
  const [loading, setLoading] = createSignal(false);
  const [error, setError] = createSignal<string | null>(null);
  const [newToken, setNewToken] = createSignal<string | null>(null);
  const [activeSnippet, setActiveSnippet] = createSignal<SnippetKey>('initialize');
  const [tokenDialogOpen, setTokenDialogOpen] = createSignal(false);
  const [mobileContentsOpen, setMobileContentsOpen] = createSignal(false);
  const [transportEnvelopeOpen, setTransportEnvelopeOpen] = createSignal(false);
  const [startupChecklistOpen, setStartupChecklistOpen] = createSignal(false);
  const [cachedTokenValue, setCachedTokenValue] = createSignal('');
  const [showSecretToken, setShowSecretToken] = createSignal(false);
  const [revokingTokenId, setRevokingTokenId] = createSignal<string | null>(null);

  const deployment = createMemo<McpDeploymentInfo>(() => {
    if (typeof window === 'undefined') {
      return {
        environment: 'custom',
        label: 'Custom',
        endpoint: '/mcp',
      };
    }
    return resolveMcpDeployment(window.location.origin, window.location.hostname);
  });
  const serverUrl = createMemo(() => deployment().endpoint);

  const envExample = createMemo(
    () => `export LOCAL_PULSE_MCP_URL="${serverUrl()}"
export LOCAL_PULSE_MCP_TOKEN="lp_mcp_<token_id>_<secret>"`
  );

  const llmInstructionsMarkdown = createMemo(() => {
    const lines: string[] = [];
    const append = (...items: string[]) => {
      lines.push(...items);
    };
    const appendNumbered = (items: readonly string[]) => {
      items.forEach((item, index) => append(`${index + 1}. ${item}`));
      append('');
    };
    const appendCodeBlock = (lang: CodeLang, code: string) => {
      append(`\`\`\`${lang}`, code, '```', '');
    };

    append('# Local Pulse MCP API Reference', '');
    append(
      'Instructions for your AI Agent to understand Local Pulse MCP capabilities, limits, and recommended workflows.',
      '',
    );

    append('## Overview', '');
    append(
      'Local Pulse MCP exposes event discovery and draft/media management through JSON-RPC on Streamable HTTP.',
      '',
    );
    append('### At a glance', '');
    OVERVIEW_AT_A_GLANCE.forEach((row, index) => {
      append(`${index + 1}. **${row.topic}**: ${row.detail}`);
    });
    append('');
    append(
      'Read calls are public. Write calls require a valid `LOCAL_PULSE_MCP_TOKEN` and remain ownership-scoped to the authenticated principal.',
      '',
    );

    append('### Usage examples', '');
    OVERVIEW_USAGE_EXAMPLES.forEach((example) => {
      append(`#### ${example.heading}`, '');
      append(example.purpose, '');
      append('Prompt to paste into your AI Agent:', '');
      appendCodeBlock('text', example.prompt);
      append('Typical agent flow:', '');
      appendNumbered(example.agentActions);
      append(`Aftermath: ${example.aftermath}`, '');
    });

    append('### Advanced use cases', '');
    append(ADVANCED_USE_CASE_SUMMARY, '');
    appendNumbered(ADVANCED_USE_CASE_POINTS);

    append('## Quickstart', '');
    appendNumbered([
      `Deployment detected: ${deployment().label}. Set the MCP endpoint to \`${serverUrl()}\`.`,
      'Export environment variables (the URL variable is optional if your MCP client config already hardcodes the endpoint).',
      'Call `initialize` and `tools/list` before invoking tool methods.',
      'Read calls are public. Write calls must include bearer token auth.',
    ]);
    appendCodeBlock('bash', envExample());
    append('### Quickstart command examples', '');
    QUICKSTART_SNIPPETS.forEach((snippet) => {
      append(`#### ${snippet.label}`, '');
      appendCodeBlock('bash', snippet.code);
    });

    append('## Authentication', '');
    appendNumbered([
      'Write scope uses bearer tokens formatted as `lp_mcp_<token_id>_<secret>`.',
      'Write scope name is `write`.',
      'Token TTL is 30 days.',
      'Max active tokens per user is 1.',
      'Token metadata can be listed, but plaintext token values are shown only at creation time.',
    ]);

    append('## Transport Protocol', '');
    appendNumbered([
      `Deployment: \`${deployment().label}\``,
      `Endpoint: \`${serverUrl()}\``,
      'JSON-RPC version: `2.0`',
      'Request methods: `initialize`, `tools/list`, `tools/call`',
      'Notification methods like `notifications/initialized` are accepted.',
      '`ping` returns an empty result object.',
    ]);
    append('Message envelope example:', '');
    appendCodeBlock('json', MESSAGE_ENVELOPE_EXAMPLE);

    append('## Tool Reference', '');
    TOOL_DOCS.forEach((tool) => {
      append(`### \`${tool.name}\``, '');
      appendNumbered([
        `Auth: ${tool.auth === 'none' ? 'none (public read)' : 'write-token (bearer required)'}`,
        `Purpose: ${tool.purpose}`,
      ]);
      append('Arguments:', '');
      appendNumbered(tool.arguments);
      append('Notes:', '');
      appendNumbered(tool.notes);
    });

    append('## Workflow Recipes', '');
    WORKFLOW_SNIPPETS.forEach((workflow) => {
      append(`### ${workflow.heading}`, '');
      appendCodeBlock('bash', workflow.code);
    });

    append('## Limits & Constraints', '');
    append('| Parameter | Bound | Notes |');
    append('| --- | --- | --- |');
    LIMIT_ROWS.forEach((row) => {
      append(`| \`${row.parameter}\` | ${row.bound} | ${row.notes} |`);
    });
    append('');

    append('## Errors & Troubleshooting', '');
    appendNumbered([
      '`-32001`: authentication required or invalid token.',
      '`-32003`: forbidden operation (for example publish via MCP).',
      '`-32004`: entity not found (event/draft/upload handle/media handle).',
      '`-32601`: unknown method or unknown tool.',
      '`-32602`: invalid params (schema/constraint mismatch).',
      '`-32603`: internal server/tool execution failure.',
    ]);
    append('Startup checklist:', '');
    appendNumbered([
      'Missing token env var in client config: export it before launching the MCP client.',
      'Endpoint mismatch: ensure client `url` points to the MCP endpoint exposed by your environment.',
      'Service unavailable: verify the MCP service is running and reachable from your client runtime network.',
    ]);

    append('## Security Model', '');
    appendNumbered([
      'Read tools are intentionally unauthenticated for discovery flows.',
      'Write tools require bearer token with explicit write scope.',
      'Token secret is hashed server-side; only hash is stored.',
      'Draft/media writes are ownership-scoped to authenticated principal.',
      'Publish path remains website-only in MCP v1 and is intentionally manual for user review and confirmation.',
    ]);

    append('## FAQ', '');
    append('### Can I publish from MCP?', '');
    append(
      'No. MCP v1 rejects publish intent by design. Final publish is intentionally manual so users can review prepared drafts and explicitly confirm in the website UI.',
      '',
    );
    append('### Can I use this server from Codex config?', '');
    append('Yes. Configure `url` and `bearer_token_env_var` in MCP client config.', '');
    append('### Can MCP read unpublished draft events?', '');
    append(
      'Event detail tools read public events. Unpublished drafts are accessible via draft tools only to the authenticated owner.',
      '',
    );

    return lines.join('\n').trim();
  });

  const loadTokens = async () => {
    if (!isAuthenticated() || !session()) {
      setTokens([]);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const records = await listMcpTokens(session()!.access_token);
      setTokens(records);
    } catch (err) {
      showErrorWithFallback(err, 'Failed to load MCP tokens', (message) => {
        setError(message);
        showToast({
          title: 'Token metadata unavailable',
          description: message,
          variant: 'error',
        });
      });
    } finally {
      setLoading(false);
    }
  };

  const handleCreateToken = async () => {
    if (!session()) {
      const message = 'Sign in to create an MCP write token.';
      setError(message);
      showToast({
        title: 'Authentication required',
        description: message,
        variant: 'warning',
      });
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const accessToken = session()!.access_token;
      let response;
      try {
        response = await createMcpToken(accessToken);
      } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 409) {
          throw error;
        }
        const detail =
          typeof error.body === 'object' &&
            error.body !== null &&
            'detail' in error.body &&
            typeof (error.body as { detail?: unknown }).detail === 'string'
            ? (error.body as { detail: string }).detail
            : '';
        if (!detail.toLowerCase().includes('maximum active mcp tokens')) {
          const uniqueName = `MCP Write Token ${new Date().toISOString().replace(/[:.]/g, '-')}`;
          response = await createMcpToken(accessToken, { name: uniqueName });
        } else {
          throw error;
        }
      }
      setNewToken(response.token);
      setCachedTokenValue(response.token);
      if (typeof window !== 'undefined') {
        window.localStorage.setItem(MCP_TOKEN_LOCAL_STORAGE_KEY, response.token);
      }
      await loadTokens();
      showToast({
        title: 'Token created',
        description: 'Copy and store the token now. It is only shown once.',
        variant: 'success',
      });
    } catch (err) {
      const message =
        err instanceof ApiError &&
          err.status === 409 &&
          typeof err.body === 'object' &&
          err.body !== null &&
          'detail' in err.body &&
          typeof (err.body as { detail?: unknown }).detail === 'string' &&
          (err.body as { detail: string }).detail.toLowerCase().includes('maximum active mcp tokens')
          ? 'Maximum active tokens reached. Existing token metadata cannot reveal the secret value. Use a previously copied token, or revoke one active token before creating a new one.'
          : err instanceof Error
            ? err.message
            : 'Failed to create MCP token';
      setError(message);
      showToast({
        title: 'Token creation failed',
        description: message,
        variant: 'error',
      });
    } finally {
      setLoading(false);
    }
  };

  const handleRevokeToken = async (token: MCPTokenRecord) => {
    if (!session()) {
      return;
    }
    setRevokingTokenId(token.id);
    try {
      await revokeMcpToken(session()!.access_token, token.id);
      await loadTokens();
      showToast({
        title: 'Token revoked',
        description: `${token.name} was revoked.`,
        variant: 'success',
      });
    } catch (err) {
      showErrorWithFallback(err, 'Failed to revoke token', (message) => {
        showToast({
          title: 'Token revoke failed',
          description: message,
          variant: 'error',
        });
      });
    } finally {
      setRevokingTokenId(null);
    }
  };

  const copyText = async (value: string, successLabel: string) => {
    return copyWithToast({
      value,
      successMessage: successLabel,
      errorMessage: 'Clipboard write failed. Copy manually from the block.',
      onSuccess: (message) => {
        showToast({
          title: 'Copied',
          description: message,
          variant: 'success',
        });
      },
      onError: (message) => {
        showToast({
          title: 'Copy failed',
          description: message,
          variant: 'error',
        });
      },
    });
  };

  const applyInstantScroll = (targetTop: number) => {
    if (typeof window === 'undefined' || typeof document === 'undefined') return;

    const html = document.documentElement;
    const body = document.body;
    const previousHtmlBehavior = html.style.scrollBehavior;
    const previousBodyBehavior = body.style.scrollBehavior;

    html.style.scrollBehavior = 'auto';
    body.style.scrollBehavior = 'auto';
    window.scrollTo({ top: targetTop, left: 0, behavior: 'auto' });
    html.style.scrollBehavior = previousHtmlBehavior;
    body.style.scrollBehavior = previousBodyBehavior;
  };

  const scheduleScrollRestore = (capturedScrollY: number) => {
    if (typeof window === 'undefined' || capturedScrollY < 48) return;

    const tryRestore = () => {
      if (window.scrollY > capturedScrollY + 32) return;
      if (Math.abs(window.scrollY - capturedScrollY) <= 2) return;
      applyInstantScroll(capturedScrollY);
    };

    // First pass in the next paint to avoid visible top-jump flicker.
    window.requestAnimationFrame(() => {
      tryRestore();
    });

    [16, 80, 180].forEach((delay) => {
      window.setTimeout(() => {
        tryRestore();
      }, delay);
    });
  };

  const runWithoutScrollJump = (action: () => void) => {
    if (typeof window === 'undefined') {
      action();
      return;
    }

    const capturedScrollY = window.scrollY;
    action();
    scheduleScrollRestore(capturedScrollY);
  };

  const preserveScrollPosition = () => {
    // preserveScrollPosition is omitted since the Accordion's native focus handling
    // combined with runWithoutScrollJump was causing rapid layout jerking.
    // Simply letting default behavior occur is smoother for collapsibles.
  };

  const resolvedTokenValue = createMemo(() => (newToken() || cachedTokenValue()).trim());
  const resolvedTokenPrefix = createMemo(() => {
    const fullToken = resolvedTokenValue();
    if (fullToken) {
      const separatorIndex = fullToken.lastIndexOf('_');
      if (separatorIndex > 0) return fullToken.slice(0, separatorIndex);
    }
    return tokens()[0]?.token_prefix?.trim() || 'lp_mcp_<token_id>';
  });
  const maskedTokenValue = createMemo(() => `${resolvedTokenPrefix()}_********`);
  const visibleTokenValue = createMemo(() => {
    const fullToken = resolvedTokenValue();
    if (showSecretToken() && fullToken) return fullToken;
    return maskedTokenValue();
  });
  const canRevealFullSecret = createMemo(() => resolvedTokenValue().length > 0);
  const tokenEnvExample = createMemo(
    () => `export LOCAL_PULSE_MCP_URL="${serverUrl()}"
export LOCAL_PULSE_MCP_TOKEN="${visibleTokenValue()}"`
  );

  createEffect(() => {
    if (typeof window === 'undefined') return;
    const savedToken = window.localStorage.getItem(MCP_TOKEN_LOCAL_STORAGE_KEY);
    if (savedToken && savedToken.trim().length > 0) {
      setCachedTokenValue(savedToken.trim());
    }
  });

  const formatTokenExpiry = (expiresAt: string | null): string => {
    if (!expiresAt) return 'Unknown';
    const parsed = new Date(expiresAt);
    if (Number.isNaN(parsed.getTime())) return expiresAt;
    return new Intl.DateTimeFormat(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      timeZoneName: 'short',
    }).format(parsed);
  };

  const TokenSetupContent = () => (
    <Show
      when={isAuthenticated()}
      fallback={
        <div class="mcp-token-stack">
          <Button class="mcp-token-create-button" disabled>
            Create MCP Write Token
          </Button>
          <p class="mcp-body text-muted-foreground">
            Sign in from the website header, then open this dialog and click the button.
          </p>
        </div>
      }
    >
      <div class="mcp-token-stack">
        <section class="mcp-token-action-row">
          <div class="flex flex-wrap items-center gap-2">
            <Button
              class="mcp-token-create-button"
              onClick={() =>
                runWithoutScrollJump(() => {
                  void handleCreateToken();
                })
              }
              disabled={loading()}
            >
              {loading() ? 'Working...' : 'Create MCP Write Token'}
            </Button>
          </div>
        </section>

        <section class="mcp-token-surface space-y-3">
          <p class="mcp-body text-muted-foreground">
            Copy export commands directly. Token secrets are only available at creation time in this
            browser session.
          </p>
          <div class="flex items-center justify-between gap-2">
            <h4 class="text-sm font-medium text-foreground">Your secret token</h4>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={!canRevealFullSecret()}
              onClick={() =>
                runWithoutScrollJump(() => setShowSecretToken((current) => !current))
              }
            >
              {showSecretToken() ? 'Hide' : 'Show'}
            </Button>
          </div>
          <CodeSnippet
            code={visibleTokenValue()}
            label="Your secret token"
            lang="text"
            copyable={showSecretToken() && canRevealFullSecret()}
          />
          <Show when={!canRevealFullSecret()}>
            <p class="text-sm text-muted-foreground">
              Full secret is unavailable here. Create a new token to reveal and copy it.
            </p>
          </Show>
          <CodeSnippet code={tokenEnvExample()} label="Export environment variables" lang="bash" />
          <Show when={newToken()}>
            <p class="text-sm text-muted-foreground">
              New token generated. Save it now; plaintext is only shown once.
            </p>
          </Show>
          <Show when={!newToken() && tokens().length > 0}>
            <p class="text-sm text-muted-foreground">
              Active token metadata is listed below. Secrets are never returned again from metadata
              endpoints.
            </p>
          </Show>
        </section>

        <Show when={tokens().length > 0}>
          <section class="space-y-3">
            <h4 class="mcp-subsection-title">Active token metadata</h4>
            <div class="grid gap-3">
              <For each={tokens()}>
                {(token) => (
                  <Card class="mcp-token-meta-card">
                    <CardContent class="mcp-token-meta-content">
                      <div class="flex items-center justify-between gap-3">
                        <p class="mcp-token-meta-name">{token.name}</p>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={revokingTokenId() === token.id || loading()}
                          onClick={() =>
                            runWithoutScrollJump(() => {
                              void handleRevokeToken(token);
                            })
                          }
                        >
                          {revokingTokenId() === token.id ? 'Revoking…' : 'Revoke'}
                        </Button>
                      </div>
                      <dl class="mcp-token-meta-list">
                        <div class="mcp-token-meta-row">
                          <dt>Prefix</dt>
                          <dd class="font-mono text-sm">{token.token_prefix}</dd>
                        </div>
                        <div class="mcp-token-meta-row">
                          <dt>Expires</dt>
                          <dd>{formatTokenExpiry(token.expires_at)}</dd>
                        </div>
                      </dl>
                    </CardContent>
                  </Card>
                )}
              </For>
            </div>
          </section>
        </Show>

        <Show when={error()}>
          <p class="mcp-body text-error-foreground">{error()}</p>
        </Show>
      </div>
    </Show>
  );

  const CodeSnippet = (props: {
    code: string;
    label?: string;
    lang?: CodeLang;
    class?: string;
    copyable?: boolean;
  }) => {
    const lang = createMemo<CodeLang>(() => props.lang ?? 'bash');
    const copyable = createMemo(() => props.copyable ?? true);
    const [html] = createResource(
      () => ({ code: props.code, lang: lang() }),
      async ({ code, lang }) => {
        const shikiLang = lang === 'text' ? 'txt' : lang;
        return codeToHtml(code, {
          lang: shikiLang,
          theme: 'github-light',
        });
      }
    );

    return (
      <div
        class={`mcp-code relative w-full overflow-hidden border border-border bg-card ${copyable() ? 'mcp-code-copyable' : ''
          } ${props.class ?? ''}`}
      >
        <Show when={copyable()}>
          <Button
            variant="secondary"
            class="mcp-code-copy-button"
            aria-label={`Copy ${props.label ?? 'snippet'}`}
            onClick={() =>
              runWithoutScrollJump(() => {
                void copyText(props.code, `${props.label ?? 'Snippet'} copied.`);
              })
            }
          >
            Copy
          </Button>
        </Show>
        <Suspense
          fallback={
            <pre class="w-full overflow-x-auto bg-card p-4 font-mono text-sm whitespace-pre">
              <code class="block w-full text-foreground">{props.code}</code>
            </pre>
          }
        >
          <Show when={html()}>
            <div class="mcp-code-content" innerHTML={html()} />
          </Show>
        </Suspense>
      </div>
    );
  };

  createEffect(() => {
    void loadTokens();
  });

  createEffect(() => {
    if (typeof document === 'undefined') return;
    document.documentElement.classList.add('mcp-flat-page');
    document.body.classList.add('mcp-flat-page');
    onCleanup(() => {
      document.documentElement.classList.remove('mcp-flat-page');
      document.body.classList.remove('mcp-flat-page');
    });
  });

  createEffect(() => {
    if (typeof window === 'undefined') return;

    const sectionIds: NavSectionId[] = NAV_ITEMS.map((item) => item.id);
    const sections = sectionIds
      .map((id) => document.getElementById(id))
      .filter((section): section is HTMLElement => section instanceof HTMLElement);
    if (sections.length === 0) return;

    const applyHashSelection = () => {
      const hash = window.location.hash.replace('#', '');
      if (isNavSectionId(hash)) {
        setActiveSection(hash);
      }
    };

    const updateActiveSection = () => {
      const snapshots: NavSectionSnapshot[] = sections.map((section) => {
        const rect = section.getBoundingClientRect();
        return {
          id: section.id as NavSectionId,
          offsetTop: section.offsetTop,
          isVisible: rect.bottom > 0 && rect.top < window.innerHeight,
        };
      });

      const nextActive = resolveActiveNavSection(
        sectionIds,
        snapshots,
        window.scrollY,
        window.innerHeight,
        document.documentElement.scrollHeight,
        window.location.hash,
      );
      setActiveSection(nextActive);
    };

    let ticking = false;
    const scheduleUpdate = () => {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(() => {
        updateActiveSection();
        ticking = false;
      });
    };

    const onHashChange = () => {
      const hash = window.location.hash.replace('#', '');
      if (isNavSectionId(hash)) {
        setActiveSection(hash);
        setMobileContentsOpen(false);
        return;
      }
      updateActiveSection();
    };

    applyHashSelection();
    updateActiveSection();
    window.addEventListener('scroll', scheduleUpdate, { passive: true });
    window.addEventListener('resize', scheduleUpdate);
    window.addEventListener('hashchange', onHashChange);

    onCleanup(() => {
      window.removeEventListener('scroll', scheduleUpdate);
      window.removeEventListener('resize', scheduleUpdate);
      window.removeEventListener('hashchange', onHashChange);
    });
  });

  return (
    <>
      <Header />
      <div class="mcp-flat mx-auto max-w-[92rem] px-4 py-8 md:px-6">
        <div class="mb-4">
          <Breadcrumb>
            <BreadcrumbList>
              <BreadcrumbItem>
                <BreadcrumbLink href="/">Local Pulse</BreadcrumbLink>
              </BreadcrumbItem>
              <BreadcrumbSeparator />
              <BreadcrumbItem>
                <BreadcrumbLink current>MCP API</BreadcrumbLink>
              </BreadcrumbItem>
            </BreadcrumbList>
          </Breadcrumb>
        </div>

        <header class="mb-8 space-y-4 border-b pb-6">
          <div class="space-y-2">
            <h1 class="mcp-title font-semibold tracking-tight">Local Pulse MCP API Reference</h1>
            <p class="mcp-body text-muted-foreground">
              A documentation-first setup page for connecting MCP clients to Local Pulse event search
              and draft tooling.
            </p>
          </div>

          <div class="flex flex-wrap gap-2">
            <Button
              class="mcp-token-cta"
              onClick={() => runWithoutScrollJump(() => setTokenDialogOpen(true))}
            >
              {isAuthenticated() ? 'Open Token Setup' : 'Sign In Then Open Token Setup'}
            </Button>
            <Button
              class="mcp-token-cta"
              title="Copy instructions for your LLM agent to familiarize it with the MCP server and its features."
              onClick={() =>
                runWithoutScrollJump(() => {
                  void copyText(llmInstructionsMarkdown(), 'LLM instructions copied.');
                })
              }
            >
              Copy LLM Instructions
            </Button>
          </div>
        </header>

        <ModalShell
          open={tokenDialogOpen()}
          onOpenChange={setTokenDialogOpen}
          lockScroll={false}
          restoreFocusOnClose={false}
          contentClass="modal-content mcp-token-dialog w-[min(96vw,52rem)] max-h-[88vh] overflow-y-auto border border-border bg-background p-0"
        >
          <div class="mcp-token-dialog-header border-b">
            <div class="mcp-token-dialog-header-row">
              <div class="mcp-token-dialog-copy">
                <h2 class="mcp-subsection-title mcp-token-dialog-title">Token Setup Dialog</h2>
                <p class="mcp-body mcp-token-dialog-description">
                  Create, copy, and review MCP write token metadata without leaving this page.
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                class="mcp-token-dialog-close"
                onClick={() => setTokenDialogOpen(false)}
                aria-label="Close dialog"
              >
                Close
              </Button>
            </div>
          </div>
          <div class="mcp-token-dialog-body">
            <TokenSetupContent />
          </div>
        </ModalShell>

        <div class="mcp-shell">
          <div class="grid grid-cols-1 items-start gap-6 md:grid-cols-[13rem_minmax(0,1fr)] lg:grid-cols-[14rem_minmax(0,1fr)]">
            <aside class="mcp-doc-left hidden border border-border p-4 sm:p-5 md:block">
              <div class="space-y-3">
                <p class="text-xs font-semibold tracking-wide uppercase">Contents</p>
              </div>
              <nav aria-label="Page contents" class="mt-4">
                <ul class="space-y-1">
                  <For each={NAV_ITEMS}>
                    {(item) => (
                      <li>
                        <a
                          href={`#${item.id}`}
                          class={`mcp-sidebar-link block px-2 py-1.5 text-sm ${activeSection() === item.id ? 'mcp-sidebar-link-active' : ''
                            }`}
                          aria-current={activeSection() === item.id ? 'location' : undefined}
                          onClick={() => setActiveSection(item.id)}
                        >
                          {item.label}
                        </a>
                      </li>
                    )}
                  </For>
                </ul>
              </nav>
            </aside>

            <main class="mcp-doc-main min-w-0 p-4 sm:p-5 md:p-0">
              <div class="mb-5 md:hidden">
                <Collapsible open={mobileContentsOpen()} onOpenChange={setMobileContentsOpen}>
                  <CollapsibleTrigger class="inline-flex h-10 w-full items-center justify-between gap-2 border border-input px-4 py-2 text-sm font-medium text-foreground ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2">
                    Contents
                    <span class="text-xs text-muted-foreground">
                      {mobileContentsOpen() ? 'Hide' : 'Show'}
                    </span>
                  </CollapsibleTrigger>
                  <CollapsibleContent class="mt-2 border border-border bg-background p-3">
                    <nav aria-label="Mobile page contents">
                      <ul class="space-y-1">
                        <For each={NAV_ITEMS}>
                          {(item) => (
                            <li>
                              <a
                                href={`#${item.id}`}
                                class={`mcp-sidebar-link block px-2 py-1.5 text-sm ${activeSection() === item.id ? 'mcp-sidebar-link-active' : ''
                                  }`}
                                aria-current={activeSection() === item.id ? 'location' : undefined}
                                onClick={() => {
                                  setActiveSection(item.id);
                                  setMobileContentsOpen(false);
                                }}
                              >
                                {item.label}
                              </a>
                            </li>
                          )}
                        </For>
                      </ul>
                    </nav>
                  </CollapsibleContent>
                </Collapsible>
              </div>

              <section id="overview" class="mcp-doc-section scroll-mt-4">
                <h2 class="mcp-section-title font-semibold tracking-tight">Overview</h2>
                <p class="mcp-body text-muted-foreground">
                  Local Pulse MCP exposes event discovery and draft/media management through JSON-RPC
                  on Streamable HTTP.
                </p>
                <div class="mcp-section-surface space-y-4">
                  <div class="mcp-table-wrap">
                    <Table class="w-full table-auto md:table-fixed">
                      <TableHeader>
                        <TableRow>
                          <TableHead class="md:w-[32%]">Topic</TableHead>
                          <TableHead>Detail</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        <For each={OVERVIEW_AT_A_GLANCE}>
                          {(row) => (
                            <TableRow>
                              <TableCell class="font-semibold">{row.topic}</TableCell>
                              <TableCell>{row.detail}</TableCell>
                            </TableRow>
                          )}
                        </For>
                      </TableBody>
                    </Table>
                  </div>
                  <p class="mcp-body text-muted-foreground">
                    Read calls are public. Write calls require a valid
                    <code> LOCAL_PULSE_MCP_TOKEN </code> and remain ownership-scoped to the
                    authenticated principal.
                  </p>
                  <div class="space-y-4">
                    <h3 class="mcp-subsection-title">Usage examples</h3>
                    <For each={OVERVIEW_USAGE_EXAMPLES}>
                      {(example) => (
                        <Callout variant="default">
                          <CalloutTitle class="mcp-callout-title">{example.heading}</CalloutTitle>
                          <CalloutContent class="mcp-callout-content">
                            <div class="space-y-3">
                              <p class="mcp-body text-muted-foreground">{example.purpose}</p>
                              <p class="mcp-body text-muted-foreground">
                                Prompt to paste into your AI Agent:
                              </p>
                              <CodeSnippet
                                code={example.prompt}
                                label={`${example.heading} prompt`}
                                lang="text"
                              />
                              <p class="mcp-body text-muted-foreground">
                                Typical agent flow:
                              </p>
                              <ol class="list-decimal space-y-2 pl-5 mcp-body text-muted-foreground">
                                <For each={example.agentActions}>
                                  {(step) => <li>{inlineCodeFromTicks(step)}</li>}
                                </For>
                              </ol>
                              <p class="mcp-body text-muted-foreground">{example.aftermath}</p>
                            </div>
                          </CalloutContent>
                        </Callout>
                      )}
                    </For>
                  </div>
                  <Callout variant="default">
                    <CalloutTitle class="mcp-callout-title">Advanced use cases</CalloutTitle>
                    <CalloutContent class="mcp-callout-content">
                      <div class="space-y-3">
                        <p class="mcp-body text-muted-foreground">
                          {ADVANCED_USE_CASE_SUMMARY}
                        </p>
                        <ol class="list-decimal space-y-2 pl-5 mcp-body text-muted-foreground">
                          <For each={ADVANCED_USE_CASE_POINTS}>
                            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
                          </For>
                        </ol>
                      </div>
                    </CalloutContent>
                  </Callout>
                </div>
              </section>

              <section id="quickstart" class="mcp-doc-section scroll-mt-4">
                <h2 class="mcp-section-title font-semibold tracking-tight">Quickstart</h2>
                <p class="mcp-body text-muted-foreground">Use this order for first-time setup.</p>
                <div class="mcp-section-surface space-y-5">
                  <ol class="mcp-quickstart-list mcp-body text-muted-foreground">
                    <li class="mcp-quickstart-item">
                      <span class="mcp-quickstart-step-index" aria-hidden="true">
                        1.
                      </span>
                      <div class="mcp-quickstart-step-content">
                        Deployment detected: <code>{deployment().label}</code>. Set the MCP endpoint
                        to <code>{serverUrl()}</code>.
                      </div>
                    </li>
                    <li class="mcp-quickstart-item">
                      <span class="mcp-quickstart-step-index" aria-hidden="true">
                        2.
                      </span>
                      <div class="mcp-quickstart-step-content">
                        Export environment variables (the URL variable is optional if your MCP
                        client config already hardcodes the endpoint).
                        <CodeSnippet code={envExample()} label="Environment block" lang="bash" />
                      </div>
                    </li>
                    <li class="mcp-quickstart-item">
                      <span class="mcp-quickstart-step-index" aria-hidden="true">
                        3.
                      </span>
                      <div class="mcp-quickstart-step-content">
                        {inlineCodeFromTicks(
                          'Call `initialize` and `tools/list` before invoking tool methods.',
                        )}
                      </div>
                    </li>
                    <li class="mcp-quickstart-item">
                      <span class="mcp-quickstart-step-index" aria-hidden="true">
                        4.
                      </span>
                      <div class="mcp-quickstart-step-content">
                        Read calls are public. Write calls must include bearer token auth.
                      </div>
                    </li>
                  </ol>
                  <div class="space-y-4 pt-4">
                    <h3 class="mcp-subsection-title">Quickstart command examples</h3>
                    <Tabs
                      class="mt-3"
                      value={activeSnippet()}
                      onChange={(value) =>
                        runWithoutScrollJump(() => setActiveSnippet(value as SnippetKey))
                      }
                    >
                      <TabsList class="mcp-quickstart-tabs h-auto w-full flex-wrap justify-start gap-0 border border-border bg-muted/30 p-0">
                        <For each={QUICKSTART_SNIPPETS}>
                          {(snippet) => (
                            <TabsTrigger
                              value={snippet.key}
                              class="mcp-quickstart-tab border border-transparent px-4 py-2 text-base font-medium text-foreground/85 hover:bg-muted/60 hover:text-foreground"
                            >
                              {snippet.label}
                            </TabsTrigger>
                          )}
                        </For>
                      </TabsList>
                      <For each={QUICKSTART_SNIPPETS}>
                        {(snippet) => (
                          <TabsContent value={snippet.key}>
                            <CodeSnippet code={snippet.code} label={snippet.label} lang="bash" />
                          </TabsContent>
                        )}
                      </For>
                    </Tabs>
                  </div>
                </div>
              </section>

              <section id="auth" class="mcp-doc-section scroll-mt-4">
                <h2 class="mcp-section-title font-semibold tracking-tight">Authentication</h2>
                <p class="mcp-body text-muted-foreground">
                  Write scope uses bearer tokens formatted as{' '}
                  <code>lp_mcp_&lt;token_id&gt;_&lt;secret&gt;</code>.
                </p>
                <div class="mcp-section-surface space-y-4">
                  <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
                    <li>{inlineCodeFromTicks('Write scope name: `write`')}</li>
                    <li>Token TTL: 30 days</li>
                    <li>Max active tokens per user: 1</li>
                    <li>
                      Token metadata can be listed; plaintext token is shown once at creation time.
                    </li>
                  </ul>
                </div>
              </section>

              <section id="transport" class="mcp-doc-section scroll-mt-4">
                <h2 class="mcp-section-title font-semibold tracking-tight">Transport Protocol</h2>
                <div class="mcp-section-surface space-y-4">
                  <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
                    <li>
                      Deployment: <code>{deployment().label}</code>
                    </li>
                    <li>
                      Endpoint: <code>{serverUrl()}</code>
                    </li>
                    <li>{inlineCodeFromTicks('JSON-RPC version: `2.0`')}</li>
                    <li>{inlineCodeFromTicks('Request methods: `initialize`, `tools/list`, `tools/call`')}</li>
                    <li>{inlineCodeFromTicks('Notification methods like `notifications/initialized` are accepted.')}</li>
                    <li>{inlineCodeFromTicks('`ping` returns an empty result object.')}</li>
                  </ul>

                  <div class="space-y-3">
                    <Button
                      type="button"
                      variant="outline"
                      class="mcp-toggle-button inline-flex h-10 items-center justify-center gap-2 border border-input px-4 py-2 text-sm font-medium text-foreground ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                      aria-expanded={transportEnvelopeOpen()}
                      onClick={() =>
                        runWithoutScrollJump(() => setTransportEnvelopeOpen((current) => !current))
                      }
                    >
                      {transportEnvelopeOpen()
                        ? 'Hide message envelope example'
                        : 'Show message envelope example'}
                    </Button>
                    <Show when={transportEnvelopeOpen()}>
                      <div class="mt-2">
                        <CodeSnippet
                          code={MESSAGE_ENVELOPE_EXAMPLE}
                          label="Message envelope"
                          lang="json"
                        />
                      </div>
                    </Show>
                  </div>
                </div>
              </section>

              <section id="tools" class="mcp-doc-section scroll-mt-4">
                <h2 class="mcp-section-title font-semibold tracking-tight">Tool Reference</h2>
                <p class="mcp-body text-muted-foreground">
                  Complete MCP v1 tool catalog. Start with the matrix, then expand details per tool.
                </p>
                <div class="mcp-section-surface space-y-5">
                  <div class="mcp-table-wrap">
                    <Table class="w-full table-auto md:table-fixed">
                      <TableHeader>
                        <TableRow>
                          <TableHead class="md:w-[34%]">Tool</TableHead>
                          <TableHead class="md:w-[16%]">Auth</TableHead>
                          <TableHead>Purpose</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        <For each={TOOL_DOCS}>
                          {(tool) => (
                            <TableRow>
                              <TableCell>
                                <code class="break-all sm:break-normal">{tool.name}</code>
                              </TableCell>
                              <TableCell class="break-words">
                                {tool.auth === 'none' ? 'none' : 'write token'}
                              </TableCell>
                              <TableCell class="break-words">{tool.purpose}</TableCell>
                            </TableRow>
                          )}
                        </For>
                      </TableBody>
                    </Table>
                  </div>

                  <Accordion multiple collapsible class="mcp-connected-accordion w-full">
                    <For each={TOOL_DOCS}>
                      {(tool) => (
                        <AccordionItem value={tool.name} class="mcp-connected-item overflow-hidden">
                          <AccordionTrigger
                            class="mcp-connected-trigger px-4 py-3 text-left hover:no-underline"
                            onPointerDown={(e) => e.preventDefault()}
                          >
                            <div class="mcp-tool-trigger-row flex flex-wrap items-center gap-3">
                              <code class="mcp-tool-name mcp-tool-trigger-name font-semibold">
                                {tool.name}
                              </code>
                              <Show when={tool.auth !== 'none'}>
                                <svg
                                  xmlns="http://www.w3.org/2000/svg"
                                  viewBox="0 0 24 24"
                                  fill="none"
                                  stroke="currentColor"
                                  stroke-width="2"
                                  stroke-linecap="round"
                                  stroke-linejoin="round"
                                  class="h-3.5 w-3.5 text-warning-foreground"
                                  aria-label="Requires write token"
                                >
                                  <rect width="18" height="11" x="3" y="11" rx="2" ry="2" />
                                  <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                                </svg>
                              </Show>
                            </div>
                          </AccordionTrigger>
                          <AccordionContent class="mcp-connected-content px-4 pb-4 mcp-body">
                            <div class="space-y-4 border-t border-border pt-3">
                              <p class="text-foreground">{tool.purpose}</p>
                              <div class="space-y-3">
                                <h4 class="mcp-subsection-title">Arguments</h4>
                                <CodeSnippet
                                  code={asYamlList(tool.arguments)}
                                  label="Arguments"
                                  lang="yaml"
                                  class="mcp-tool-detail-block"
                                  copyable={false}
                                />
                              </div>
                              <div class="space-y-3">
                                <h4 class="mcp-subsection-title">Notes</h4>
                                <CodeSnippet
                                  code={asYamlList(tool.notes)}
                                  label="Notes"
                                  lang="yaml"
                                  class="mcp-tool-detail-block"
                                  copyable={false}
                                />
                              </div>
                            </div>
                          </AccordionContent>
                        </AccordionItem>
                      )}
                    </For>
                  </Accordion>
                </div>
              </section>

              <section id="workflows" class="mcp-doc-section scroll-mt-4">
                <h2 class="mcp-section-title font-semibold tracking-tight">Workflow Recipes</h2>
                <div class="mcp-section-surface space-y-4">
                  <div class="grid gap-5">
                    <For each={WORKFLOW_SNIPPETS}>
                      {(workflow, index) => (
                        <div
                          class={`space-y-4 ${index() === 0 ? '' : 'border-t border-border pt-6'}`}
                        >
                          <h3 class="mcp-subsection-title">{workflow.heading}</h3>
                          <CodeSnippet code={workflow.code} lang="bash" label={workflow.heading} />
                        </div>
                      )}
                    </For>
                  </div>
                  <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
                    <li>
                      {inlineCodeFromTicks('Use `lp_upload_<uuid>` from `create_upload_session` in the commit step.')}
                    </li>
                    <li>
                      {inlineCodeFromTicks('Use `lp_media_<uuid>` from `commit_upload` in the attach step.')}
                    </li>
                    <li>
                      {inlineCodeFromTicks(
                        'After attaching media, call `lp.drafts.save` to persist metadata/status updates.',
                      )}
                    </li>
                  </ul>
                </div>
              </section>

              <section id="limits" class="mcp-doc-section scroll-mt-4">
                <h2 class="mcp-section-title font-semibold tracking-tight">
                  Limits &amp; Constraints
                </h2>
                <div class="mcp-section-surface">
                  <div class="mcp-table-wrap">
                    <Table class="w-full table-auto md:table-fixed">
                      <TableHeader>
                        <TableRow>
                          <TableHead class="md:w-[34%]">Parameter</TableHead>
                          <TableHead class="md:w-[19%]">Bound</TableHead>
                          <TableHead>Notes</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        <For each={LIMIT_ROWS}>
                          {(limit) => (
                            <TableRow>
                              <TableCell>
                                <code class="break-all sm:break-normal">{limit.parameter}</code>
                              </TableCell>
                              <TableCell class="break-words">{limit.bound}</TableCell>
                              <TableCell class="break-words">{limit.notes}</TableCell>
                            </TableRow>
                          )}
                        </For>
                      </TableBody>
                    </Table>
                  </div>
                </div>
              </section>

              <section id="errors" class="mcp-doc-section scroll-mt-4">
                <h2 class="mcp-section-title font-semibold tracking-tight">
                  Errors &amp; Troubleshooting
                </h2>
                <div class="mcp-section-surface space-y-4">
                  <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
                    <li>{inlineCodeFromTicks('`-32001`: authentication required or invalid token.')}</li>
                    <li>{inlineCodeFromTicks('`-32003`: forbidden operation (for example publish via MCP).')}</li>
                    <li>
                      {inlineCodeFromTicks(
                        '`-32004`: entity not found (event/draft/upload handle/media handle).',
                      )}
                    </li>
                    <li>{inlineCodeFromTicks('`-32601`: unknown method or unknown tool.')}</li>
                    <li>{inlineCodeFromTicks('`-32602`: invalid params (schema/constraint mismatch).')}</li>
                    <li>{inlineCodeFromTicks('`-32603`: internal server/tool execution failure.')}</li>
                  </ul>

                  <div class="space-y-3">
                    <Button
                      type="button"
                      variant="outline"
                      class="mcp-toggle-button inline-flex h-10 items-center justify-center gap-2 border border-input px-4 py-2 text-sm font-medium text-foreground ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                      aria-expanded={startupChecklistOpen()}
                      onClick={() =>
                        runWithoutScrollJump(() => setStartupChecklistOpen((current) => !current))
                      }
                    >
                      {startupChecklistOpen()
                        ? 'Hide common startup issues'
                        : 'Show common startup issues'}
                    </Button>
                    <Show when={startupChecklistOpen()}>
                      <div class="mt-2">
                        <Callout variant="default">
                          <CalloutTitle class="mcp-callout-title">Startup checklist</CalloutTitle>
                          <CalloutContent class="mcp-callout-content">
                            <ul class="list-disc space-y-2 pl-5 mcp-body">
                              <li>
                                Missing token env var in client config: export it before launching
                                the MCP client.
                              </li>
                              <li>
                                Endpoint mismatch: ensure client <code>url</code> points to the MCP
                                endpoint exposed by your environment.
                              </li>
                              <li>
                                Service unavailable: verify the MCP service is running and reachable
                                from your client runtime network.
                              </li>
                            </ul>
                          </CalloutContent>
                        </Callout>
                      </div>
                    </Show>
                  </div>
                </div>
              </section>

              <section id="security" class="mcp-doc-section scroll-mt-4">
                <h2 class="mcp-section-title font-semibold tracking-tight">Security Model</h2>
                <div class="mcp-section-surface">
                  <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
                    <li>Read tools are intentionally unauthenticated for discovery flows.</li>
                    <li>Write tools require bearer token with explicit write scope.</li>
                    <li>Token secret is hashed server-side; only hash is stored.</li>
                    <li>Draft/media writes are ownership-scoped to authenticated principal.</li>
                    <li>
                      Publish path remains website-only in MCP v1 and is intentionally manual for
                      user review and confirmation.
                    </li>
                  </ul>
                </div>
              </section>

              <section id="faq" class="mcp-doc-section scroll-mt-4">
                <h2 class="mcp-section-title font-semibold tracking-tight">FAQ</h2>
                <div class="mcp-section-surface">
                  <Accordion collapsible class="mcp-connected-accordion w-full">
                    <AccordionItem value="faq-publish" class="mcp-connected-item overflow-hidden">
                      <AccordionTrigger
                        class="mcp-connected-trigger mcp-faq-trigger px-4 py-3 hover:no-underline"
                      >
                        Can I publish from MCP?
                      </AccordionTrigger>
                      <AccordionContent class="mcp-connected-content mcp-body px-4 pb-4 text-muted-foreground">
                        No. MCP v1 rejects publish intent by design. Final publish is intentionally
                        manual so you can review the prepared draft and explicitly confirm in the
                        website UI.
                      </AccordionContent>
                    </AccordionItem>
                    <AccordionItem value="faq-config" class="mcp-connected-item overflow-hidden">
                      <AccordionTrigger
                        class="mcp-connected-trigger mcp-faq-trigger px-4 py-3 hover:no-underline"
                      >
                        Can I use this server from Codex config?
                      </AccordionTrigger>
                      <AccordionContent class="mcp-connected-content mcp-body px-4 pb-4 text-muted-foreground">
                        Yes. Configure <code>url</code> and <code>bearer_token_env_var</code> in MCP
                        client config.
                      </AccordionContent>
                    </AccordionItem>
                    <AccordionItem value="faq-detail" class="mcp-connected-item overflow-hidden">
                      <AccordionTrigger
                        class="mcp-connected-trigger mcp-faq-trigger px-4 py-3 hover:no-underline"
                      >
                        Why does detail fetch return not found?
                      </AccordionTrigger>
                      <AccordionContent class="mcp-connected-content mcp-body px-4 pb-4 text-muted-foreground">
                        Event detail tools read public events. Unpublished drafts are accessible
                        through write draft tools, not public event detail endpoints.
                      </AccordionContent>
                    </AccordionItem>
                  </Accordion>
                </div>
              </section>
            </main>
          </div>
        </div>
      </div>
      <Footer />
    </>
  );
}

export default MCPConnect;
