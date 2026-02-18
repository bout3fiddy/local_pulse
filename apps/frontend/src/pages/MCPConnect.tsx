import { createEffect, createMemo, createSignal, For, Show } from 'solid-js';
import { createMcpToken, listMcpTokens, type MCPTokenRecord } from '@/lib/api/mcp';
import { useAuth } from '@/stores/auth';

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

type ToolDoc = {
  name: string;
  auth: 'none' | 'write-token';
  purpose: string;
  arguments: string[];
  notes: string[];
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
    notes: ['Publish is intentionally rejected in MCP v1. Publish on website UI.'],
  },
];

function MCPConnect() {
  const { session, isAuthenticated } = useAuth();
  const [tokens, setTokens] = createSignal<MCPTokenRecord[]>([]);
  const [loading, setLoading] = createSignal(false);
  const [error, setError] = createSignal<string | null>(null);
  const [newToken, setNewToken] = createSignal<string | null>(null);
  const [copyState, setCopyState] = createSignal<'idle' | 'copied' | 'error'>('idle');

  const serverUrl = createMemo(() => {
    if (typeof window === 'undefined') {
      return '/mcp';
    }
    return `${window.location.origin}/mcp`;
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
      const message = err instanceof Error ? err.message : 'Failed to load MCP tokens';
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const handleCreateToken = async () => {
    if (!session()) {
      setError('Sign in to create an MCP write token.');
      return;
    }

    setLoading(true);
    setError(null);
    setNewToken(null);
    setCopyState('idle');
    try {
      const response = await createMcpToken(session()!.access_token);
      setNewToken(response.token);
      await loadTokens();
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to create MCP token';
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const handleCopyToken = async () => {
    const token = newToken();
    if (!token) return;

    try {
      await navigator.clipboard.writeText(token);
      setCopyState('copied');
    } catch {
      setCopyState('error');
    }
  };

  createEffect(() => {
    void loadTokens();
  });

  const initializeExample = `curl -s "$MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'`;

  const toolsListExample = `curl -s "$MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'`;

  const searchExample = `curl -s "$MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"lp.search.events","arguments":{"query":"music","city":"Amsterdam","limit":5}}}'`;

  const writeExample = `curl -s "$MCP_URL" \\
  -H 'content-type: application/json' \\
  -H "Authorization: Bearer $LOCAL_PULSE_MCP_TOKEN" \\
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"lp.drafts.create_from_input","arguments":{"urls":["https://example.com/event"],"location_hint":"city center","status":"uploading"}}}'`;

  const mediaFlowExample = `# 1) Create upload session
tools/call: lp.media.create_upload_session

# 2) PUT file bytes to upload_url returned by step 1
curl -X PUT "$UPLOAD_URL" --data-binary @poster.jpg

# 3) Commit upload and get media_handle
tools/call: lp.media.commit_upload

# 4) Attach media to draft
tools/call: lp.drafts.attach_media`;

  return (
    <div class="mx-auto max-w-7xl px-4 py-8 text-fg-primary">
      <header class="mb-8 border-b border-border pb-6">
        <h1 class="text-3xl font-bold">MCP API Documentation</h1>
        <p class="mt-2 text-sm text-fg-secondary">
          Local Pulse MCP server reference. This page is intentionally documentation-first and kept
          simple.
        </p>
      </header>

      <div class="grid grid-cols-1 gap-8 lg:grid-cols-[240px,1fr]">
        <aside class="h-fit rounded border border-border bg-bg-secondary p-4 lg:sticky lg:top-6">
          <p class="mb-3 text-xs font-semibold uppercase tracking-wide text-fg-muted">Contents</p>
          <nav>
            <ul class="space-y-2 text-sm">
              <For each={NAV_ITEMS}>
                {(item) => (
                  <li>
                    <a href={`#${item.id}`} class="text-fg-secondary hover:text-fg-primary">
                      {item.label}
                    </a>
                  </li>
                )}
              </For>
            </ul>
          </nav>
        </aside>

        <main class="space-y-10 text-sm leading-6">
          <section id="overview" class="space-y-3">
            <h2 class="text-2xl font-semibold">Overview</h2>
            <p class="text-fg-secondary">
              Local Pulse MCP exposes event discovery and draft/media management through JSON-RPC on
              Streamable HTTP.
            </p>
            <ul class="list-disc space-y-1 pl-5 text-fg-secondary">
              <li>Read tools are public.</li>
              <li>Write tools require a write token.</li>
              <li>All write operations are ownership-restricted.</li>
              <li>Publish is explicitly disabled in MCP v1.</li>
            </ul>
          </section>

          <section id="quickstart" class="space-y-3">
            <h2 class="text-2xl font-semibold">Quickstart</h2>
            <ol class="list-decimal space-y-2 pl-5 text-fg-secondary">
              <li>Set server URL: <code>{serverUrl()}</code></li>
              <li>Call <code>initialize</code>.</li>
              <li>Call <code>tools/list</code> to discover tools.</li>
              <li>Use read tools directly; use write tools with bearer token.</li>
            </ol>
            <div class="space-y-2">
              <p class="font-medium">Environment variables</p>
              <pre class="overflow-x-auto rounded border border-border bg-bg-secondary p-3 text-xs">
{`export MCP_URL="${serverUrl()}"
export LOCAL_PULSE_MCP_TOKEN="lp_mcp_<token_id>_<secret>"`}
              </pre>
            </div>
            <div class="space-y-2">
              <p class="font-medium">Initialize</p>
              <pre class="overflow-x-auto rounded border border-border bg-bg-secondary p-3 text-xs">
{initializeExample}
              </pre>
            </div>
            <div class="space-y-2">
              <p class="font-medium">List tools</p>
              <pre class="overflow-x-auto rounded border border-border bg-bg-secondary p-3 text-xs">
{toolsListExample}
              </pre>
            </div>
          </section>

          <section id="auth" class="space-y-3">
            <h2 class="text-2xl font-semibold">Authentication</h2>
            <p class="text-fg-secondary">
              Write scope uses bearer tokens formatted as <code>lp_mcp_&lt;token_id&gt;_&lt;secret&gt;</code>.
            </p>
            <ul class="list-disc space-y-1 pl-5 text-fg-secondary">
              <li>Write scope name: <code>write</code></li>
              <li>Token TTL: 30 days</li>
              <li>Max active tokens per user: 1</li>
              <li>Token metadata can be listed; plaintext token is shown only once at creation.</li>
            </ul>

            <h3 class="text-lg font-semibold">Token Setup (Website)</h3>
            <Show
              when={isAuthenticated()}
              fallback={(
                <p class="text-fg-secondary">
                  Sign in first, then return to this page to create a write token.
                </p>
              )}
            >
              <div class="space-y-3 rounded border border-border p-4">
                <button
                  type="button"
                  class="rounded border border-border bg-bg-secondary px-3 py-2 text-sm hover:bg-bg-tertiary disabled:opacity-60"
                  onClick={() => void handleCreateToken()}
                  disabled={loading()}
                >
                  {loading() ? 'Working...' : 'Create MCP Write Token'}
                </button>

                <Show when={newToken()}>
                  <div class="space-y-2">
                    <p class="font-medium">Save this token now (displayed once):</p>
                    <pre class="overflow-x-auto rounded border border-border bg-bg-secondary p-3 text-xs">
{newToken()}
                    </pre>
                    <button
                      type="button"
                      class="rounded border border-border px-3 py-2 text-sm hover:bg-bg-secondary"
                      onClick={() => void handleCopyToken()}
                    >
                      {copyState() === 'copied' ? 'Copied' : 'Copy Token'}
                    </button>
                    <Show when={copyState() === 'error'}>
                      <p class="text-sm text-error">Copy failed. Copy manually from the token block.</p>
                    </Show>
                  </div>
                </Show>

                <Show when={tokens().length > 0}>
                  <div class="space-y-2">
                    <p class="font-medium">Active token metadata</p>
                    <For each={tokens()}>
                      {(token) => (
                        <div class="rounded border border-border bg-bg-secondary px-3 py-2">
                          <div>{token.name}</div>
                          <div class="text-fg-secondary">Prefix: {token.token_prefix}</div>
                          <div class="text-fg-secondary">Expires: {token.expires_at ?? 'unknown'}</div>
                        </div>
                      )}
                    </For>
                  </div>
                </Show>

                <Show when={error()}>
                  <p class="text-sm text-error">{error()}</p>
                </Show>
              </div>
            </Show>
          </section>

          <section id="transport" class="space-y-3">
            <h2 class="text-2xl font-semibold">Transport Protocol</h2>
            <ul class="list-disc space-y-1 pl-5 text-fg-secondary">
              <li>Endpoint: <code>{serverUrl()}</code></li>
              <li>JSON-RPC version: <code>2.0</code></li>
              <li>Request methods: <code>initialize</code>, <code>tools/list</code>, <code>tools/call</code></li>
              <li>Notification methods like <code>notifications/initialized</code> are accepted.</li>
              <li><code>ping</code> returns an empty result object.</li>
            </ul>
            <div class="space-y-2">
              <p class="font-medium">Message envelope</p>
              <pre class="overflow-x-auto rounded border border-border bg-bg-secondary p-3 text-xs">
{`{
  "jsonrpc": "2.0",
  "id": 123,
  "method": "tools/call",
  "params": {
    "name": "lp.search.events",
    "arguments": {"query": "music"}
  }
}`}
              </pre>
            </div>
          </section>

          <section id="tools" class="space-y-3">
            <h2 class="text-2xl font-semibold">Tool Reference</h2>
            <p class="text-fg-secondary">
              Complete tool catalog for MCP v1. Read tools are public; write tools require bearer
              token with write scope.
            </p>
            <div class="overflow-x-auto rounded border border-border">
              <table class="min-w-full border-collapse text-left text-sm">
                <thead class="bg-bg-secondary">
                  <tr>
                    <th class="border-b border-border px-3 py-2">Tool</th>
                    <th class="border-b border-border px-3 py-2">Auth</th>
                    <th class="border-b border-border px-3 py-2">Purpose</th>
                  </tr>
                </thead>
                <tbody>
                  <For each={TOOL_DOCS}>
                    {(tool) => (
                      <tr>
                        <td class="border-b border-border px-3 py-2">
                          <code>{tool.name}</code>
                        </td>
                        <td class="border-b border-border px-3 py-2">
                          {tool.auth === 'none' ? 'none' : 'write token'}
                        </td>
                        <td class="border-b border-border px-3 py-2 text-fg-secondary">{tool.purpose}</td>
                      </tr>
                    )}
                  </For>
                </tbody>
              </table>
            </div>

            <div class="space-y-2">
              <For each={TOOL_DOCS}>
                {(tool) => (
                  <details class="rounded border border-border p-3">
                    <summary class="cursor-pointer font-medium">
                      <code>{tool.name}</code>
                    </summary>
                    <div class="mt-2 space-y-2">
                      <p class="text-fg-secondary">{tool.purpose}</p>
                      <div>
                        <p class="font-medium">Arguments</p>
                        <ul class="list-disc space-y-1 pl-5 text-fg-secondary">
                          <For each={tool.arguments}>{(arg) => <li>{arg}</li>}</For>
                        </ul>
                      </div>
                      <div>
                        <p class="font-medium">Notes</p>
                        <ul class="list-disc space-y-1 pl-5 text-fg-secondary">
                          <For each={tool.notes}>{(note) => <li>{note}</li>}</For>
                        </ul>
                      </div>
                    </div>
                  </details>
                )}
              </For>
            </div>
          </section>

          <section id="workflows" class="space-y-3">
            <h2 class="text-2xl font-semibold">Workflow Recipes</h2>
            <h3 class="text-lg font-semibold">Read-only event search</h3>
            <pre class="overflow-x-auto rounded border border-border bg-bg-secondary p-3 text-xs">
{searchExample}
            </pre>

            <h3 class="text-lg font-semibold">Create a draft (write)</h3>
            <pre class="overflow-x-auto rounded border border-border bg-bg-secondary p-3 text-xs">
{writeExample}
            </pre>

            <h3 class="text-lg font-semibold">Media upload flow (write)</h3>
            <pre class="overflow-x-auto rounded border border-border bg-bg-secondary p-3 text-xs">
{mediaFlowExample}
            </pre>
            <ul class="list-disc space-y-1 pl-5 text-fg-secondary">
              <li>
                Use <code>lp_upload_&lt;uuid&gt;</code> from <code>create_upload_session</code> in commit step.
              </li>
              <li>
                Use <code>lp_media_&lt;uuid&gt;</code> from <code>commit_upload</code> in attach step.
              </li>
              <li>
                After attaching media, call <code>lp.drafts.save</code> for final metadata/status persistence.
              </li>
            </ul>
          </section>

          <section id="limits" class="space-y-3">
            <h2 class="text-2xl font-semibold">Limits &amp; Constraints</h2>
            <ul class="list-disc space-y-1 pl-5 text-fg-secondary">
              <li>Search: <code>limit</code> max 25, cursor max 200.</li>
              <li>Draft list: <code>limit</code> max 50, cursor max 500.</li>
              <li>Detail section list max 6 sections per request.</li>
              <li>Upload session TTL: 900 seconds.</li>
              <li>Upload max size: 52,428,800 bytes.</li>
              <li>Upload media types: image or video.</li>
              <li>
                <code>timezone</code> requires <code>time_intent</code> on search.
              </li>
            </ul>
          </section>

          <section id="errors" class="space-y-3">
            <h2 class="text-2xl font-semibold">Errors &amp; Troubleshooting</h2>
            <ul class="list-disc space-y-1 pl-5 text-fg-secondary">
              <li>
                <code>-32001</code>: authentication required or invalid token.
              </li>
              <li>
                <code>-32003</code>: forbidden operation (for example publish via MCP).
              </li>
              <li>
                <code>-32004</code>: entity not found (event/draft/upload handle/media handle).
              </li>
              <li>
                <code>-32601</code>: unknown method or unknown tool.
              </li>
              <li>
                <code>-32602</code>: invalid params (schema/constraint mismatch).
              </li>
              <li>
                <code>-32603</code>: internal server/tool execution failure.
              </li>
            </ul>

            <h3 class="text-lg font-semibold">Common startup issues</h3>
            <ul class="list-disc space-y-1 pl-5 text-fg-secondary">
              <li>
                Missing token env var in MCP client config: set and export it before launching client.
              </li>
              <li>
                Devcontainer networking: use <code>http://host.docker.internal:8004/mcp</code> instead of localhost.
              </li>
              <li>
                Local service down: confirm <code>./scripts/local/start.sh</code> is running and MCP is on port 8004.
              </li>
            </ul>
          </section>

          <section id="security" class="space-y-3">
            <h2 class="text-2xl font-semibold">Security Model</h2>
            <ul class="list-disc space-y-1 pl-5 text-fg-secondary">
              <li>Read tools are intentionally unauthenticated for discovery flows.</li>
              <li>Write tools require bearer token with explicit write scope.</li>
              <li>Token secret is hashed server-side; only hash is stored.</li>
              <li>Draft/media writes are ownership-scoped to authenticated principal.</li>
              <li>Publish path remains website-only in MCP v1.</li>
            </ul>
          </section>

          <section id="faq" class="space-y-3">
            <h2 class="text-2xl font-semibold">FAQ</h2>
            <details class="rounded border border-border p-3">
              <summary class="cursor-pointer font-medium">Can I publish from MCP?</summary>
              <p class="mt-2 text-fg-secondary">
                No. MCP v1 rejects publish intent by design. Use website UI to publish.
              </p>
            </details>
            <details class="rounded border border-border p-3">
              <summary class="cursor-pointer font-medium">Can I use this server from Codex config?</summary>
              <p class="mt-2 text-fg-secondary">
                Yes. Configure <code>url</code> and <code>bearer_token_env_var</code> in MCP client
                config.
              </p>
            </details>
            <details class="rounded border border-border p-3">
              <summary class="cursor-pointer font-medium">Why does detail fetch return not found?</summary>
              <p class="mt-2 text-fg-secondary">
                Event detail tools read public events. Unpublished drafts are accessible through write
                draft tools, not public event detail endpoints.
              </p>
            </details>
          </section>
        </main>
      </div>
    </div>
  );
}

export default MCPConnect;
