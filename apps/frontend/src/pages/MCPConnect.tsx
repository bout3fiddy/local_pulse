import {
  createEffect,
  createMemo,
  createResource,
  createSignal,
  For,
  onCleanup,
  Show,
  type Setter,
  type JSX,
} from 'solid-js';
import { codeToHtml } from 'shiki';
import { createMcpToken, listMcpTokens, type MCPTokenRecord } from '@/lib/api/mcp';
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
import { Toaster, showToast } from '@/components/solidui/toast';
import ModalShell from '@/components/ui/ModalShell';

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

type NavSectionId = (typeof NAV_ITEMS)[number]['id'];
const NAV_SCROLL_OFFSET = 176;

const isNavSectionId = (value: string): value is NavSectionId =>
  NAV_ITEMS.some((item) => item.id === value);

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
    detail: 'Publish is website-only in MCP v1.',
  },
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

type SnippetKey = 'initialize' | 'tools-list' | 'search' | 'write';
type CodeLang = 'bash' | 'json' | 'text';

const QUICKSTART_SNIPPETS: { key: SnippetKey; label: string; code: string }[] = [
  {
    key: 'initialize',
    label: 'Initialize',
    code: `curl -s "$MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'`,
  },
  {
    key: 'tools-list',
    label: 'List tools',
    code: `curl -s "$MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'`,
  },
  {
    key: 'search',
    label: 'Search (read)',
    code: `curl -s "$MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"lp.search.events","arguments":{"query":"music","city":"Amsterdam","limit":5}}}'`,
  },
  {
    key: 'write',
    label: 'Create draft (write)',
    code: `curl -s "$MCP_URL" \\
  -H 'content-type: application/json' \\
  -H "Authorization: Bearer $LOCAL_PULSE_MCP_TOKEN" \\
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"lp.drafts.create_from_input","arguments":{"urls":["https://example.com/event"],"location_hint":"city center","status":"uploading"}}}'`,
  },
];

const WORKFLOW_SNIPPETS = [
  {
    heading: 'Read-only event search',
    code: `curl -s "$MCP_URL" \\
  -H 'content-type: application/json' \\
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"lp.search.events","arguments":{"query":"music","city":"Amsterdam","limit":5}}}'`,
  },
  {
    heading: 'Create a draft (write)',
    code: `curl -s "$MCP_URL" \\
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
  const [copyState, setCopyState] = createSignal<'idle' | 'copied' | 'error'>('idle');
  const [activeSnippet, setActiveSnippet] = createSignal<SnippetKey>('initialize');
  const [tokenDialogOpen, setTokenDialogOpen] = createSignal(false);
  const [transportEnvelopeOpen, setTransportEnvelopeOpen] = createSignal(false);
  const [startupChecklistOpen, setStartupChecklistOpen] = createSignal(false);

  const serverUrl = createMemo(() => {
    if (typeof window === 'undefined') {
      return '/mcp';
    }
    return `${window.location.origin}/mcp`;
  });

  const envExample = createMemo(
    () => `export MCP_URL="${serverUrl()}"
export LOCAL_PULSE_MCP_TOKEN="lp_mcp_<token_id>_<secret>"`
  );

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
      showToast({
        title: 'Token metadata unavailable',
        description: message,
        variant: 'error',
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
    setNewToken(null);
    setCopyState('idle');
    try {
      const response = await createMcpToken(session()!.access_token);
      setNewToken(response.token);
      await loadTokens();
      showToast({
        title: 'Token created',
        description: 'Copy and store the token now. It is only shown once.',
        variant: 'success',
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to create MCP token';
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

  const copyText = async (value: string, successLabel: string) => {
    try {
      await navigator.clipboard.writeText(value);
      showToast({
        title: 'Copied',
        description: successLabel,
        variant: 'success',
      });
      return true;
    } catch {
      showToast({
        title: 'Copy failed',
        description: 'Clipboard write failed. Copy manually from the block.',
        variant: 'error',
      });
      return false;
    }
  };

  const toggleExpandedPreservingScroll = (setOpen: Setter<boolean>) => {
    if (typeof window === 'undefined') {
      setOpen((current) => !current);
      return;
    }

    const scrollYBeforeToggle = window.scrollY;
    setOpen((current) => !current);

    const restoreScrollPosition = () => {
      if (Math.abs(window.scrollY - scrollYBeforeToggle) > 4) {
        window.scrollTo({ top: scrollYBeforeToggle, left: 0, behavior: 'instant' });
      }
    };

    window.requestAnimationFrame(() => {
      restoreScrollPosition();
      window.setTimeout(restoreScrollPosition, 0);
      window.setTimeout(restoreScrollPosition, 80);
    });
  };

  const handleCopyToken = async () => {
    const token = newToken();
    if (!token) return;
    const copied = await copyText(token, 'Token copied to clipboard.');
    setCopyState(copied ? 'copied' : 'error');
  };

  const TokenSetupContent = () => (
    <Show
      when={isAuthenticated()}
      fallback={
        <div class="space-y-3">
          <Button disabled>Create MCP Write Token</Button>
          <p class="mcp-body text-muted-foreground">
            Sign in from the website header, then open this dialog and click the button.
          </p>
        </div>
      }
    >
      <div class="flex flex-wrap items-center gap-2">
        <Button onClick={() => void handleCreateToken()} disabled={loading()}>
          {loading() ? 'Working...' : 'Create MCP Write Token'}
        </Button>
      </div>

      <Show when={newToken()}>
        <div class="space-y-2">
          <p class="mcp-body text-muted-foreground">
            Save this token now. It is only displayed once.
          </p>
          <CodeSnippet code={newToken() ?? ''} label="Token" lang="text" />
          <Button variant="secondary" onClick={() => void handleCopyToken()}>
            {copyState() === 'copied' ? 'Copied' : 'Copy Token'}
          </Button>
          <Show when={copyState() === 'error'}>
            <p class="text-sm text-error-foreground">
              Copy failed. Copy manually from the token block.
            </p>
          </Show>
        </div>
      </Show>

      <Show when={tokens().length > 0}>
        <div class="space-y-2">
          <h4 class="mcp-subsection-title">Active token metadata</h4>
          <div class="grid gap-2">
            <For each={tokens()}>
              {(token) => (
                <Card>
                  <CardContent class="space-y-1 pt-4 mcp-body">
                    <p class="font-medium">{token.name}</p>
                    <p class="text-muted-foreground">Prefix: {token.token_prefix}</p>
                    <p class="text-muted-foreground">Expires: {token.expires_at ?? 'unknown'}</p>
                  </CardContent>
                </Card>
              )}
            </For>
          </div>
        </div>
      </Show>

      <Show when={error()}>
        <p class="mcp-body text-error-foreground">{error()}</p>
      </Show>
    </Show>
  );

  const CodeSnippet = (props: { code: string; label: string; lang?: CodeLang; class?: string }) => {
    const lang = createMemo<CodeLang>(() => props.lang ?? 'bash');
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
        class={`mcp-code w-full overflow-hidden border border-border bg-card ${props.class ?? ''}`}
      >
        <div class="flex items-center justify-between gap-3 border-b border-border bg-muted/40 px-3 py-2">
          <span class="text-xs font-semibold uppercase tracking-wide text-foreground">
            {props.label}
          </span>
          <Button
            variant="ghost"
            class="h-7 px-2 text-xs text-foreground hover:bg-muted"
            onClick={() => void copyText(props.code, `${props.label} copied.`)}
          >
            Copy
          </Button>
        </div>
        <Show
          when={html()}
          fallback={
            <pre class="w-full overflow-x-auto bg-card p-4 font-mono text-sm whitespace-pre">
              <code class="block w-full text-foreground">{props.code}</code>
            </pre>
          }
        >
          <div class="mcp-code-content" innerHTML={html() ?? ''} />
        </Show>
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
      const scrollPosition = window.scrollY + NAV_SCROLL_OFFSET;
      let current: NavSectionId = sectionIds[0];

      for (const section of sections) {
        if (section.offsetTop <= scrollPosition && isNavSectionId(section.id)) {
          current = section.id;
          continue;
        }
        break;
      }

      const atBottom =
        window.innerHeight + Math.ceil(window.scrollY) >= document.documentElement.scrollHeight - 2;
      if (atBottom) {
        current = sectionIds[sectionIds.length - 1];
      }

      setActiveSection(current);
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
    <div class="mcp-flat mx-auto max-w-[92rem] px-4 py-8 md:px-6">
      <Toaster />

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
          <Button onClick={() => setTokenDialogOpen(true)}>
            {isAuthenticated() ? 'Open Token Setup' : 'Sign In Then Open Token Setup'}
          </Button>
        </div>
      </header>

      <ModalShell
        open={tokenDialogOpen()}
        onOpenChange={setTokenDialogOpen}
        contentClass="modal-content w-[min(96vw,54rem)] max-h-[88vh] overflow-y-auto border border-border bg-background p-0"
      >
        <div class="space-y-2 border-b px-4 py-3">
          <div class="flex items-start justify-between gap-4">
            <div class="space-y-2">
              <h2 class="mcp-subsection-title">Token Setup Dialog</h2>
              <p class="mcp-body text-muted-foreground">
                Create, copy, and review MCP write token metadata without leaving this page.
              </p>
            </div>
            <Button
              variant="outline"
              size="sm"
              class="rounded-none"
              onClick={() => setTokenDialogOpen(false)}
              aria-label="Close dialog"
            >
              Close
            </Button>
          </div>
        </div>
        <div class="px-4 pb-4">
          <TokenSetupContent />
        </div>
      </ModalShell>

      <div class="mcp-shell">
        <div class="grid grid-cols-1 items-start gap-6 md:grid-cols-[13rem_minmax(0,1fr)] lg:grid-cols-[14rem_minmax(0,1fr)]">
          <aside class="mcp-doc-left hidden border border-border p-4 sm:p-5 md:block">
            <div class="space-y-3">
              <p class="text-xs font-semibold tracking-wide uppercase">Contents</p>
              <p class="text-sm text-muted-foreground">Jump to a section</p>
            </div>
            <nav aria-label="Page contents" class="mt-4">
              <ul class="space-y-1">
                <For each={NAV_ITEMS}>
                  {(item) => (
                    <li>
                      <a
                        href={`#${item.id}`}
                        class={`mcp-sidebar-link block px-2 py-1.5 text-sm ${
                          activeSection() === item.id ? 'mcp-sidebar-link-active' : ''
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
              <Collapsible>
                <CollapsibleTrigger class="inline-flex h-10 w-full items-center justify-between gap-2 border border-input px-4 py-2 text-sm font-medium text-foreground ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2">
                  Contents
                </CollapsibleTrigger>
                <CollapsibleContent class="mt-2 border border-border bg-background p-3">
                  <nav aria-label="Mobile page contents">
                    <ul class="space-y-1">
                      <For each={NAV_ITEMS}>
                        {(item) => (
                          <li>
                            <a
                              href={`#${item.id}`}
                              class={`mcp-sidebar-link block px-2 py-1.5 text-sm ${
                                activeSection() === item.id ? 'mcp-sidebar-link-active' : ''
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
                <Callout variant="default">
                  <CalloutTitle class="mcp-callout-title">Important boundary</CalloutTitle>
                  <CalloutContent class="mcp-callout-content">
                    MCP v1 lets clients prepare and maintain drafts. Final publish remains a website
                    UI action by design.
                  </CalloutContent>
                </Callout>
              </div>
            </section>

            <section id="quickstart" class="mcp-doc-section scroll-mt-4">
              <h2 class="mcp-section-title font-semibold tracking-tight">Quickstart</h2>
              <p class="mcp-body text-muted-foreground">Use this order for first-time setup.</p>
              <div class="mcp-section-surface space-y-5">
                <ol class="list-decimal space-y-3 pl-5 mcp-body text-muted-foreground">
                  <li>
                    Set the MCP endpoint to <code>{serverUrl()}</code>.
                  </li>
                  <li>
                    Export required environment variables.
                    <div class="mt-2">
                      <CodeSnippet code={envExample()} label="Environment block" lang="bash" />
                    </div>
                  </li>
                  <li>Call `initialize` and `tools/list` before invoking tool methods.</li>
                  <li>Read calls are public. Write calls must include bearer token auth.</li>
                </ol>
                <div class="space-y-3 border-t border-border pt-4">
                  <h3 class="mcp-subsection-title">Quickstart command examples</h3>
                  <Tabs
                    value={activeSnippet()}
                    onChange={(value) => setActiveSnippet(value as SnippetKey)}
                  >
                    <TabsList class="mcp-quickstart-tabs h-auto w-full flex-wrap justify-start gap-0 border border-border bg-muted/30 p-0">
                      <For each={QUICKSTART_SNIPPETS}>
                        {(snippet) => (
                          <TabsTrigger
                            value={snippet.key}
                            class="mcp-quickstart-tab border border-transparent px-4 py-2 text-base font-medium text-foreground/85 hover:bg-muted/60 hover:text-foreground data-[selected]:border-foreground data-[selected]:bg-accent data-[selected]:text-accent-foreground data-[selected]:shadow-none"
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
                  <li>Write scope name: `write`</li>
                  <li>Token TTL: 30 days</li>
                  <li>Max active tokens per user: 1</li>
                  <li>
                    Token metadata can be listed; plaintext token is shown once at creation time.
                  </li>
                </ul>

                <Callout variant="warning">
                  <CalloutTitle class="mcp-callout-title">Token naming</CalloutTitle>
                  <CalloutContent class="space-y-3">
                    <p class="mcp-body">
                      Client config must reference <code>LOCAL_PULSE_MCP_TOKEN</code> exactly.
                      Variants such as <code>LOCAL_PULSE_MCP_TOKEN_LOCAL</code> will not be picked
                      up unless client config also points to that name.
                    </p>
                    <p class="mcp-body text-warning-foreground">
                      MCP clients read env vars by exact key. If config targets
                      <code> LOCAL_PULSE_MCP_TOKEN </code> but your shell exports a different key,
                      auth fails before tool calls.
                    </p>
                  </CalloutContent>
                </Callout>

                <div class="space-y-3 border-t border-border pt-3">
                  <h3 class="mcp-subsection-title">Token Setup (Website)</h3>
                  <Button onClick={() => setTokenDialogOpen(true)}>
                    {isAuthenticated() ? 'Open Token Setup' : 'Sign In Then Open Token Setup'}
                  </Button>
                  <p class="mcp-body text-muted-foreground">
                    Token creation, copy, and metadata actions are in the setup dialog for quick
                    access.
                  </p>
                </div>
              </div>
            </section>

            <section id="transport" class="mcp-doc-section scroll-mt-4">
              <h2 class="mcp-section-title font-semibold tracking-tight">Transport Protocol</h2>
              <div class="mcp-section-surface space-y-4">
                <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
                  <li>
                    Endpoint: <code>{serverUrl()}</code>
                  </li>
                  <li>JSON-RPC version: `2.0`</li>
                  <li>Request methods: `initialize`, `tools/list`, `tools/call`</li>
                  <li>Notification methods like `notifications/initialized` are accepted.</li>
                  <li>`ping` returns an empty result object.</li>
                </ul>

                <div class="space-y-3">
                  <button
                    type="button"
                    class="inline-flex h-10 items-center justify-center gap-2 border border-input px-4 py-2 text-sm font-medium text-foreground ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                    aria-expanded={transportEnvelopeOpen()}
                    onClick={(event) => {
                      event.preventDefault();
                      toggleExpandedPreservingScroll(setTransportEnvelopeOpen);
                    }}
                  >
                    Toggle Message Envelope Example
                  </button>
                  <Show when={transportEnvelopeOpen()}>
                    <CodeSnippet
                      code={MESSAGE_ENVELOPE_EXAMPLE}
                      label="Message envelope"
                      lang="json"
                    />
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
                        <AccordionTrigger class="mcp-connected-trigger px-4 py-3 text-left hover:no-underline">
                          <div class="flex flex-wrap items-center gap-3">
                            <code class="mcp-tool-name font-semibold">{tool.name}</code>
                            <Badge variant={tool.auth === 'none' ? 'secondary' : 'warning'}>
                              {tool.auth === 'none' ? 'Public read' : 'Write token'}
                            </Badge>
                          </div>
                        </AccordionTrigger>
                        <AccordionContent class="mcp-connected-content px-4 pb-4 mcp-body">
                          <div class="space-y-4 border-t border-border pt-3">
                            <p class="text-foreground">{tool.purpose}</p>
                            <div class="space-y-2">
                              <h4 class="mcp-subsection-title">Arguments</h4>
                              <ul class="space-y-2">
                                <For each={tool.arguments}>
                                  {(argument) => (
                                    <li class="flex items-start gap-2 text-muted-foreground">
                                      <span class="mt-1.5 inline-block size-1.5 shrink-0 bg-foreground/70" />
                                      <code class="break-words text-sm">{argument}</code>
                                    </li>
                                  )}
                                </For>
                              </ul>
                            </div>
                            <div class="space-y-2">
                              <h4 class="mcp-subsection-title">Notes</h4>
                              <ul class="space-y-2">
                                <For each={tool.notes}>
                                  {(note) => (
                                    <li class="flex items-start gap-2 text-muted-foreground">
                                      <span class="mt-1.5 inline-block size-1.5 shrink-0 bg-foreground/55" />
                                      <span>{note}</span>
                                    </li>
                                  )}
                                </For>
                              </ul>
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
                <div class="grid gap-3">
                  <For each={WORKFLOW_SNIPPETS}>
                    {(workflow, index) => (
                      <div
                        class={`space-y-2 ${index() === 0 ? '' : 'border-t border-border pt-3'}`}
                      >
                        <h3 class="mcp-subsection-title">{workflow.heading}</h3>
                        <CodeSnippet code={workflow.code} label={workflow.heading} lang="bash" />
                      </div>
                    )}
                  </For>
                </div>
                <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
                  <li>
                    Use <code>lp_upload_&lt;uuid&gt;</code> from `create_upload_session` in the
                    commit step.
                  </li>
                  <li>
                    Use <code>lp_media_&lt;uuid&gt;</code> from `commit_upload` in the attach step.
                  </li>
                  <li>
                    After attaching media, call `lp.drafts.save` to persist metadata/status updates.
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
                  <li>`-32001`: authentication required or invalid token.</li>
                  <li>`-32003`: forbidden operation (for example publish via MCP).</li>
                  <li>`-32004`: entity not found (event/draft/upload handle/media handle).</li>
                  <li>`-32601`: unknown method or unknown tool.</li>
                  <li>`-32602`: invalid params (schema/constraint mismatch).</li>
                  <li>`-32603`: internal server/tool execution failure.</li>
                </ul>

                <div class="space-y-3">
                  <button
                    type="button"
                    class="inline-flex h-10 items-center justify-center gap-2 border border-input px-4 py-2 text-sm font-medium text-foreground ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                    aria-expanded={startupChecklistOpen()}
                    onClick={(event) => {
                      event.preventDefault();
                      toggleExpandedPreservingScroll(setStartupChecklistOpen);
                    }}
                  >
                    Show common startup issues
                  </button>
                  <Show when={startupChecklistOpen()}>
                    <Callout variant="default">
                      <CalloutTitle class="mcp-callout-title">Startup checklist</CalloutTitle>
                      <CalloutContent class="mcp-callout-content">
                        <ul class="list-disc space-y-2 pl-5 mcp-body">
                          <li>
                            Missing token env var in client config: export it before launching the
                            MCP client.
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
                  <li>Publish path remains website-only in MCP v1.</li>
                </ul>
              </div>
            </section>

            <section id="faq" class="mcp-doc-section scroll-mt-4">
              <h2 class="mcp-section-title font-semibold tracking-tight">FAQ</h2>
              <div class="mcp-section-surface">
                <Accordion collapsible class="mcp-connected-accordion w-full">
                  <AccordionItem value="faq-publish" class="mcp-connected-item overflow-hidden">
                    <AccordionTrigger class="mcp-connected-trigger mcp-faq-trigger px-4 py-3 hover:no-underline">
                      Can I publish from MCP?
                    </AccordionTrigger>
                    <AccordionContent class="mcp-connected-content mcp-body px-4 pb-4 text-muted-foreground">
                      No. MCP v1 rejects publish intent by design. Use website UI to publish.
                    </AccordionContent>
                  </AccordionItem>
                  <AccordionItem value="faq-config" class="mcp-connected-item overflow-hidden">
                    <AccordionTrigger class="mcp-connected-trigger mcp-faq-trigger px-4 py-3 hover:no-underline">
                      Can I use this server from Codex config?
                    </AccordionTrigger>
                    <AccordionContent class="mcp-connected-content mcp-body px-4 pb-4 text-muted-foreground">
                      Yes. Configure <code>url</code> and <code>bearer_token_env_var</code> in MCP
                      client config.
                    </AccordionContent>
                  </AccordionItem>
                  <AccordionItem value="faq-detail" class="mcp-connected-item overflow-hidden">
                    <AccordionTrigger class="mcp-connected-trigger mcp-faq-trigger px-4 py-3 hover:no-underline">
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
  );
}

export default MCPConnect;
