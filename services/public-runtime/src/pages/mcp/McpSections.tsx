import {
  createMemo,
  createResource,
  createSignal,
  For,
  Show,
  Suspense,
  type Accessor,
  type JSX,
} from "solid-js";
import { codeToHtml } from "shiki";
import { Button } from "@design-system/components/solidui/button";
import {
  Callout,
  CalloutContent,
} from "@design-system/components/solidui/callout";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@design-system/components/solidui/table";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@design-system/components/solidui/tabs";
import {
  type CodeLang,
  ERROR_POINTS,
  FAQ_ACCORDION_ITEMS,
  LIMIT_ROWS,
  OVERVIEW_USAGE_EXAMPLES,
  QUICKSTART_SNIPPETS,
  type NavItem,
  type SnippetKey,
  STARTUP_CHECKLIST_POINTS,
  TOOL_DOCS,
  WORKFLOW_SNIPPETS,
  CLI_INSTALL_POINTS,
  CLI_AUTH_POINTS,
  CLI_PUBLISH_MODES,
  CLI_EVENT_JSON_SECTIONS,
  CLI_PUBLISH_QUALITY_TIPS,
  CLI_AUDIT_CHECKS,
  CLI_AUDIT_DESCRIPTION,
  CLI_AUDIT_EXAMPLE,
  CLI_AUDIT_JSON_NOTE,
  CLI_PUBLISH_FLAGS,
  CLI_PUBLISH_EXAMPLES,
  CLI_PUBLISH_MEDIA_TYPES,
  CLI_EXIT_CODES,
  CLI_SEARCH_POINTS,
  CLI_SEARCH_EXAMPLE,
  CLI_DRAFTS_POINTS,
  CLI_DRAFTS_EXAMPLE,
  CLI_EDIT_POINTS,
  CLI_EDIT_EVENT_FIELDS,
  CLI_EDIT_EXAMPLES,
} from "@/content/mcp/referenceContent";
import type { CliTokenRecord } from "@/lib/api/mcp";
import { copyMcpText } from "./copyMcpText";
import type { McpDeploymentInfo } from "./mcpDeploymentTypes";

// ---------------------------------------------------------------------------
// Shared utilities
// ---------------------------------------------------------------------------

export const asYamlList = (items: string[]): string =>
  items.map((item) => `- ${item}`).join("\n");

export const inlineCodeFromTicks = (text: string): JSX.Element => {
  const segments = text.split(/`([^`]+)`/g);
  return (
    <>
      {segments.map((segment, index) =>
        index % 2 === 1 ? <code>{segment}</code> : segment,
      )}
    </>
  );
};

// ---------------------------------------------------------------------------
// CodeSnippet
// ---------------------------------------------------------------------------

export const CodeSnippet = (props: {
  code: string;
  label?: string;
  lang?: CodeLang;
  class?: string;
  copyable?: boolean;
  runWithoutScrollJump: (action: () => void) => void;
}) => {
  const lang = createMemo<CodeLang>(() => props.lang ?? "bash");
  const copyable = createMemo(() => props.copyable ?? true);
  const [copied, setCopied] = createSignal(false);
  const [html] = createResource(
    () => ({ code: props.code, lang: lang() }),
    async ({ code, lang }) => {
      const shikiLang = lang === "text" ? "txt" : lang;
      return codeToHtml(code, {
        lang: shikiLang,
        theme: "github-light",
      });
    },
  );

  const handleCopy = () => {
    props.runWithoutScrollJump(() => {
      void copyMcpText(props.code, `${props.label ?? "Snippet"} copied.`);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };

  return (
    <div
      class={`mcp-code relative w-full overflow-hidden border border-border bg-card ${
        copyable() ? "mcp-code-copyable" : ""
      } ${props.class ?? ""}`}
    >
      <Show when={copyable()}>
        <Button
          variant="secondary"
          class="mcp-code-copy-button"
          aria-label={`Copy ${props.label ?? "snippet"}`}
          onClick={handleCopy}
        >
          {copied() ? <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" width="14" height="14"><path stroke-linecap="round" stroke-linejoin="round" d="m4.5 12.75 6 6 9-13.5" /></svg> : <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" width="14" height="14"><path stroke-linecap="round" stroke-linejoin="round" d="M15.666 3.888A2.25 2.25 0 0 0 13.5 2.25h-3c-1.03 0-1.9.693-2.166 1.638m7.332 0c.055.194.084.4.084.612v0a.75.75 0 0 1-.75.75H9a.75.75 0 0 1-.75-.75v0c0-.212.03-.418.084-.612m7.332 0c.646.049 1.288.11 1.927.184 1.1.128 1.907 1.077 1.907 2.185V19.5a2.25 2.25 0 0 1-2.25 2.25H6.75A2.25 2.25 0 0 1 4.5 19.5V6.257c0-1.108.806-2.057 1.907-2.185a48.208 48.208 0 0 1 1.927-.184" /></svg>}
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

// ---------------------------------------------------------------------------
// TokenSetupContent
// ---------------------------------------------------------------------------

export type TokenSetupContentProps = {
  isAuthenticated: Accessor<boolean>;
  loading: Accessor<boolean>;
  createToken: () => Promise<void>;
  showSecretToken: Accessor<boolean>;
  setShowSecretToken: (
    setter: boolean | ((prev: boolean) => boolean),
  ) => boolean;
  canRevealFullSecret: Accessor<boolean>;
  visibleTokenValue: Accessor<string>;
  tokenEnvExample: Accessor<string>;
  newToken: Accessor<string | null>;
  tokens: Accessor<CliTokenRecord[]>;
  error: Accessor<string | null>;
  revokeToken: (token: CliTokenRecord) => Promise<void>;
  revokingTokenId: Accessor<string | null>;
  formatTokenExpiry: (expiresAt: string | null) => string;
  runWithoutScrollJump: (action: () => void) => void;
};

export const TokenSetupContent = (props: TokenSetupContentProps) => (
  <Show
    when={props.isAuthenticated()}
    fallback={
      <div class="mcp-token-stack">
        <Button class="mcp-token-create-button" disabled>
          Create CLI Token
        </Button>
        <p class="mcp-body">
          Sign in from the website header, then open this dialog and click the
          button.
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
              props.runWithoutScrollJump(() => {
                void props.createToken();
              })
            }
            disabled={props.loading()}
          >
            {props.loading() ? "Working..." : "Create CLI Token"}
          </Button>
        </div>
      </section>

      <section class="mcp-token-surface space-y-3">
        <p class="mcp-token-body-text">
          Token secrets are only shown at creation time. Copy immediately.
        </p>
        <div class="flex items-center justify-between gap-2">
          <h4 class="mcp-token-label">Your CLI token</h4>
          <button
            type="button"
            disabled={!props.canRevealFullSecret()}
            onClick={() =>
              props.runWithoutScrollJump(() =>
                props.setShowSecretToken((current) => !current),
              )
            }
            class="mcp-token-small-btn"
          >
            {props.showSecretToken() ? "Hide" : "Show"}
          </button>
        </div>
        <CodeSnippet
          code={props.visibleTokenValue()}
          label="Your CLI token"
          lang="text"
          copyable={props.showSecretToken() && props.canRevealFullSecret()}
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
        <Show when={!props.canRevealFullSecret()}>
          <p class="text-sm text-muted-foreground">
            Full secret is unavailable here. Create a new token to reveal and
            copy it.
          </p>
        </Show>
      </section>

      <div class="mcp-stack" style="gap: 8px;">
        <span class="mcp-token-label">Environment variables</span>
        <CodeSnippet
          code={props.tokenEnvExample()}
          label="Export CLI environment variables"
          lang="bash"
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
      </div>

      <Show when={props.newToken()}>
        <p class="mcp-token-body-text">
          New token generated. Save it now; plaintext is only shown once.
        </p>
      </Show>

      <Show when={props.tokens().length > 0}>
        <section class="space-y-3">
          <div class="grid gap-3">
            <For each={props.tokens()}>
              {(token) => (
                <div class="mcp-token-meta-card">
                  <div class="mcp-token-meta-content">
                    <dl class="mcp-token-meta-list">
                      <div class="mcp-token-meta-row">
                        <dt>Created</dt>
                        <dd>{token.token_prefix}</dd>
                      </div>
                      <div class="mcp-token-meta-row">
                        <dt>Expires</dt>
                        <dd>{props.formatTokenExpiry(token.expires_at)}</dd>
                      </div>
                      <div class="mcp-token-meta-row">
                        <dt>Status</dt>
                        <dd class="mcp-token-status-active">Active</dd>
                      </div>
                    </dl>
                    <button
                      type="button"
                      disabled={
                        props.revokingTokenId() === token.id ||
                        props.loading()
                      }
                      onClick={() =>
                        props.runWithoutScrollJump(() => {
                          void props.revokeToken(token);
                        })
                      }
                      class="mcp-token-revoke-btn"
                    >
                      {props.revokingTokenId() === token.id
                        ? "Revoking\u2026"
                        : "Revoke Token"}
                    </button>
                  </div>
                </div>
              )}
            </For>
          </div>
        </section>
      </Show>

      <Show when={props.error()}>
        <p class="mcp-body text-error-foreground">{props.error()}</p>
      </Show>
    </div>
  </Show>
);

// ---------------------------------------------------------------------------
// SectionTitleRow — h2 title with inline prev/next navigation
// ---------------------------------------------------------------------------

type SectionTitleRowProps = {
  title: string;
  prevSection: NavItem | null;
  nextSection: NavItem | null;
  onNavigate: (id: string) => void;
};

const SectionTitleRow = (props: SectionTitleRowProps) => (
  <div class="mcp-section-title-row">
    <h2 class="mcp-section-title">{props.title}</h2>
    <nav class="mcp-inline-nav" aria-label="Section navigation">
      <Show when={props.prevSection}>
        {(prev) => (
          <button class="mcp-prev-next-btn" onClick={() => props.onNavigate(prev().id)}>
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" width="14" height="14"><path stroke-linecap="round" stroke-linejoin="round" d="M15.75 19.5 8.25 12l7.5-7.5" /></svg>
            {prev().label}
          </button>
        )}
      </Show>
      <Show when={props.nextSection}>
        {(next) => (
          <button class="mcp-prev-next-btn" onClick={() => props.onNavigate(next().id)}>
            {next().label}
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" width="14" height="14"><path stroke-linecap="round" stroke-linejoin="round" d="m8.25 4.5 7.5 7.5-7.5 7.5" /></svg>
          </button>
        )}
      </Show>
    </nav>
  </div>
);

// ---------------------------------------------------------------------------
// McpDocSections — the main documentation body rendered inside <main>
// ---------------------------------------------------------------------------

export type McpDocSectionsProps = {
  activeSection: Accessor<string>;
  setActiveSection: (id: string) => void;
  prevSection: Accessor<NavItem | null>;
  nextSection: Accessor<NavItem | null>;
  activeSnippet: Accessor<SnippetKey>;
  setActiveSnippet: (key: SnippetKey) => void;
  deployment: Accessor<McpDeploymentInfo>;
  serverUrl: Accessor<string>;
  envExample: Accessor<string>;
  runWithoutScrollJump: (action: () => void) => void;
};

export const McpDocSections = (props: McpDocSectionsProps) => {
  const toolLimits = createMemo(() => {
    const map = new Map<string, string[]>();
    for (const row of LIMIT_ROWS) {
      const toolName = row.parameter.split(".").slice(0, -1).join(".");
      const existing = map.get(toolName) ?? [];
      existing.push(`${row.parameter.split(".").pop()}: ${row.bound}`);
      map.set(toolName, existing);
    }
    return map;
  });

  return (
    <>
      <Show when={props.activeSection() === "overview"}>
      <section id="overview">
        <SectionTitleRow title="Overview" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
        <p class="mcp-body">
          Local Pulse MCP exposes read-only event discovery
          through JSON-RPC on Streamable HTTP.
        </p>
        <div class="mcp-section-surface space-y-4">
          <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
            <li>
              {inlineCodeFromTicks(
                "JSON-RPC over Streamable HTTP at `/mcp`. Public, read-only, no auth required.",
              )}
            </li>
            <li>
              {inlineCodeFromTicks(
                "3 tools: `localpulse.search.events`, `localpulse.events.get_summary`, `localpulse.events.get_detail`",
              )}
            </li>
            <li>
              {inlineCodeFromTicks(
                "Event submission uses the `localpulse` CLI. Create a token on this page, then run `localpulse auth login`.",
              )}
            </li>
          </ul>
          <div class="mcp-stack" style="gap: 12px; margin-top: 8px;">
            <h3 class="mcp-subsection-title" style="margin-bottom: 0;">Usage examples</h3>
            <Tabs defaultValue={OVERVIEW_USAGE_EXAMPLES[0]?.heading ?? "search"}>
              <TabsList class="mcp-quickstart-tabs">
                <For each={OVERVIEW_USAGE_EXAMPLES}>
                  {(example) => (
                    <TabsTrigger
                      value={example.heading}
                      class="mcp-quickstart-tab"
                    >
                      {example.heading}
                    </TabsTrigger>
                  )}
                </For>
              </TabsList>
              <For each={OVERVIEW_USAGE_EXAMPLES}>
                {(example) => (
                  <TabsContent value={example.heading}>
                    <div class="mcp-stack" style="gap: 12px; padding-top: 12px; max-width: 640px;">
                      <p style="font-size: 14px; color: #5A524A; line-height: 1.5;">{example.purpose}</p>
                      <div class="mcp-stack" style="gap: 6px;">
                        <span style="font-family: var(--font-mono); font-size: 11px; font-weight: 600; color: #8A7E74; letter-spacing: 0.04em; text-transform: uppercase;">Prompt to paste into your AI Agent:</span>
                        <CodeSnippet
                          code={example.prompt}
                          label={`${example.heading} prompt`}
                          lang="text"
                          runWithoutScrollJump={props.runWithoutScrollJump}
                        />
                      </div>
                      <div class="mcp-stack" style="gap: 6px;">
                        <span style="font-family: var(--font-mono); font-size: 11px; font-weight: 600; color: #8A7E74; letter-spacing: 0.04em; text-transform: uppercase;">Typical agent flow:</span>
                        <ol style="list-style: decimal; padding-left: 20px; display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: #5A524A; line-height: 1.5;">
                          <For each={example.agentActions}>
                            {(step) => <li>{inlineCodeFromTicks(step)}</li>}
                          </For>
                        </ol>
                      </div>
                      <Show when={example.aftermath}>
                        <p style="font-size: 12px; color: #8A7E74; line-height: 1.5;">{example.aftermath}</p>
                      </Show>
                    </div>
                  </TabsContent>
                )}
              </For>
            </Tabs>
          </div>
          <p class="mcp-body text-sm text-muted-foreground">
            MCP is intentionally unauthenticated and read-only. Token secrets are hashed server-side.
          </p>
        </div>
      </section>
      </Show>

      <Show when={props.activeSection() === "quickstart"}>
      <section id="quickstart">
        <SectionTitleRow title="Quickstart" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
        <p class="mcp-body">Use this order for first-time setup.</p>
        <div class="mcp-section-surface space-y-5">
          <Callout variant="default">
            <CalloutContent class="mcp-callout-content">
              <p class="mcp-body">
                MCP read tools are public — no bearer token needed. For authenticated submission via the CLI, see the CLI tab.
              </p>
            </CalloutContent>
          </Callout>
          <ol class="mcp-quickstart-list mcp-body text-muted-foreground">
            <li class="mcp-quickstart-item">
              <span class="mcp-quickstart-step-index" aria-hidden="true">
                1.
              </span>
              <div class="mcp-quickstart-step-content">
                Set the MCP endpoint to <code>{props.serverUrl()}</code>.
              </div>
            </li>
            <li class="mcp-quickstart-item">
              <span class="mcp-quickstart-step-index" aria-hidden="true">
                2.
              </span>
              <div class="mcp-quickstart-step-content">
                Export environment variables (the URL variable is optional if your
                MCP client config already hardcodes the endpoint).
                <CodeSnippet
                  code={props.envExample()}
                  label="Environment block"
                  lang="bash"
                  runWithoutScrollJump={props.runWithoutScrollJump}
                />
              </div>
            </li>
            <li class="mcp-quickstart-item">
              <span class="mcp-quickstart-step-index" aria-hidden="true">
                3.
              </span>
              <div class="mcp-quickstart-step-content">
                {inlineCodeFromTicks(
                  "Call `initialize` and `tools/list` before invoking tool methods.",
                )}
              </div>
            </li>
            <li class="mcp-quickstart-item">
              <span class="mcp-quickstart-step-index" aria-hidden="true">
                4.
              </span>
              <div class="mcp-quickstart-step-content">
                Read calls are public. Use <code>localpulse publish</code> for authenticated submission. Pass{" "}
                <code>--json</code> for structured output.
              </div>
            </li>
          </ol>
          <div class="space-y-4 pt-4">
            <h3 class="mcp-subsection-title">Quickstart command examples</h3>
            <Tabs
              class="mt-3"
              value={props.activeSnippet()}
              onChange={(value) =>
                props.runWithoutScrollJump(() =>
                  props.setActiveSnippet(value as SnippetKey),
                )
              }
            >
              <TabsList class="mcp-quickstart-tabs">
                <For each={QUICKSTART_SNIPPETS}>
                  {(snippet) => (
                    <TabsTrigger
                      value={snippet.key}
                      class="mcp-quickstart-tab"
                    >
                      {snippet.label}
                    </TabsTrigger>
                  )}
                </For>
              </TabsList>
              <For each={QUICKSTART_SNIPPETS}>
                {(snippet) => (
                  <TabsContent value={snippet.key}>
                    <CodeSnippet
                      code={snippet.code}
                      label={snippet.label}
                      lang="bash"
                      runWithoutScrollJump={props.runWithoutScrollJump}
                    />
                  </TabsContent>
                )}
              </For>
            </Tabs>
          </div>
        </div>
      </section>
      </Show>

      <Show when={props.activeSection() === "tools"}>
      <section id="tools">
        <SectionTitleRow title="Tools" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
        <p class="mcp-body">
          Complete MCP v1 tool catalog.
        </p>
        <div class="mcp-stack" style="gap: 24px;">
          <For each={TOOL_DOCS}>
            {(tool) => (
              <div class="mcp-stack" style="gap: 8px; padding: 16px; background: #FFFAF5; border-radius: 8px; border: 1px solid rgba(31,24,20,0.06);">
                <div style="display: flex; align-items: baseline; gap: 8px;">
                  <code style="font-weight: 600; font-size: 14px;">{tool.name}</code>
                  <span class="text-muted-foreground" style="font-size: 13px;">— {tool.purpose}</span>
                </div>
                <CodeSnippet
                  code={asYamlList([...tool.arguments, '', ...tool.notes.map(n => `# ${n}`)])}
                  label={tool.name}
                  lang="yaml"
                  class="mcp-tool-detail-block"
                  copyable={false}
                  runWithoutScrollJump={props.runWithoutScrollJump}
                />
                <Show when={toolLimits().get(tool.name)}>
                  {(limits) => (
                    <ul class="mcp-body list-disc pl-5 text-muted-foreground" style="font-size: 13px;">
                      <For each={limits()}>
                        {(limit) => <li>{limit}</li>}
                      </For>
                    </ul>
                  )}
                </Show>
              </div>
            )}
          </For>
        </div>
      </section>
      </Show>

      <Show when={props.activeSection() === "workflows"}>
      <section id="workflows">
        <SectionTitleRow title="Workflow Recipes" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
        <div class="mcp-section-surface space-y-4">
          <div class="grid gap-5">
            <For each={WORKFLOW_SNIPPETS}>
              {(workflow, index) => (
                <div
                  class={`mcp-stack ${index() === 0 ? "" : "border-t border-border pt-6"}`}
                  style="gap: 10px;"
                >
                  <h3 class="mcp-subsection-title">{workflow.heading}</h3>
                  <CodeSnippet
                    code={workflow.code}
                    lang="bash"
                    label={workflow.heading}
                    runWithoutScrollJump={props.runWithoutScrollJump}
                  />
                </div>
              )}
            </For>
          </div>
          <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
            <li>
              {inlineCodeFromTicks(
                "Use read-only MCP tools to gather context, but hand off the actual submission to `localpulse publish`.",
              )}
            </li>
            <li>
              {inlineCodeFromTicks(
                "Use `localpulse publish --json` to get structured output with poster IDs and URLs after submission.",
              )}
            </li>
            <li>
              {inlineCodeFromTicks(
                "Use `localpulse drafts create` to stage a draft for review without publishing.",
              )}
            </li>
          </ul>
        </div>
      </section>
      </Show>

      <Show when={props.activeSection() === "faq"}>
      <section id="faq">
        <SectionTitleRow title="FAQ" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
        <div class="mcp-stack" style="gap: 20px;">
          <For each={FAQ_ACCORDION_ITEMS}>
            {(item) => (
              <div class="mcp-stack" style="gap: 4px;">
                <h3 class="mcp-faq-heading">{item.question}</h3>
                <p class="mcp-body text-muted-foreground">{item.answer}</p>
              </div>
            )}
          </For>
          <div class="mcp-stack" style="gap: 4px;">
            <h3 class="mcp-faq-heading">What do the error codes mean?</h3>
            <ul class="mcp-body list-disc space-y-1 pl-5 text-muted-foreground">
              <For each={ERROR_POINTS}>
                {(point) => <li>{inlineCodeFromTicks(point)}</li>}
              </For>
            </ul>
          </div>
          <div class="mcp-stack" style="gap: 4px;">
            <h3 class="mcp-faq-heading">Common startup issues</h3>
            <ul class="mcp-body list-disc space-y-1 pl-5 text-muted-foreground">
              <For each={STARTUP_CHECKLIST_POINTS}>
                {(point) => <li>{inlineCodeFromTicks(point)}</li>}
              </For>
            </ul>
          </div>
        </div>
      </section>
      </Show>
    </>
  );
};

// ---------------------------------------------------------------------------
// CLI Documentation Sections
// ---------------------------------------------------------------------------

type CliDocSectionsProps = {
  activeSection: Accessor<string>;
  setActiveSection: (id: string) => void;
  prevSection: Accessor<NavItem | null>;
  nextSection: Accessor<NavItem | null>;
  runWithoutScrollJump: (action: () => void) => void;
};

export const CliDocSections = (props: CliDocSectionsProps) => (
  <>
    {/* Install */}
    <Show when={props.activeSection() === "cli-install"}>
    <section id="cli-install">
      <SectionTitleRow title="Install" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
      <div class="mcp-section-surface space-y-4">
        <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
          <For each={CLI_INSTALL_POINTS}>
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>
        <CodeSnippet
          lang="bash"
          code={"# Zero-install (recommended)\nbunx @localpulse/cli --help\n\n# Or install globally\nbun add -g @localpulse/cli"}
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
      </div>
    </section>
    </Show>

    {/* Authentication */}
    <Show when={props.activeSection() === "cli-auth"}>
    <section id="cli-auth">
      <SectionTitleRow title="Authentication" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
      <div class="mcp-section-surface space-y-4">
        <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
          <For each={CLI_AUTH_POINTS}>
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>
        <CodeSnippet
          lang="bash"
          code={"# Login with a token\nlocalpulse auth login --token lp_cli_<uuid>_<secret>\n\n# Or login interactively\nlocalpulse auth login\n\n# Check authentication status\nlocalpulse auth status\n\n# Logout\nlocalpulse auth logout"}
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
      </div>
    </section>
    </Show>

    {/* Publish */}
    <Show when={props.activeSection() === "cli-publish"}>
    <section id="cli-publish">
      <SectionTitleRow title="Publish" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
      <div class="mcp-section-surface space-y-6">
        <p class="mcp-body text-muted-foreground">
          {inlineCodeFromTicks("`localpulse publish` validates, audits, and publishes an event from a JSON file and poster image. The quality audit blocks publishing if key fields are missing — use `--force` to bypass.")}
        </p>

        {/* Modes table */}
        <div class="mcp-table-wrap">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Flag</TableHead>
                <TableHead>Mode</TableHead>
                <TableHead>Description</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <For each={CLI_PUBLISH_MODES}>
                {(mode) => (
                  <TableRow>
                    <TableCell class="font-mono text-xs">{mode.flag}</TableCell>
                    <TableCell class="font-medium">{mode.label}</TableCell>
                    <TableCell class="text-muted-foreground">{mode.description}</TableCell>
                  </TableRow>
                )}
              </For>
            </TableBody>
          </Table>
        </div>

        {/* Examples */}
        <div class="mcp-stack" style="gap: 10px;">
          <h3 class="mcp-subsection-title">Examples</h3>
          <CodeSnippet
            lang="bash"
            code={`# Publish an event\n${CLI_PUBLISH_EXAMPLES.publish}\n\n# Publish with extra media\n${CLI_PUBLISH_EXAMPLES.extras}\n\n# Bypass quality audit\n${CLI_PUBLISH_EXAMPLES.force}\n\n# Validate and audit without uploading\n${CLI_PUBLISH_EXAMPLES.dryRun}`}
            runWithoutScrollJump={props.runWithoutScrollJump}
          />
        </div>

        {/* Event JSON schema */}
        <div class="mcp-stack" style="gap: 10px;">
          <h3 class="mcp-subsection-title">Event JSON Schema</h3>
          <p class="mcp-body text-muted-foreground">
            {inlineCodeFromTicks("The event JSON matches the `EventDraftData` schema. Whatever you put in the JSON is what shows up on the event page.")}
          </p>
          <div class="mcp-stack" style="gap: 16px;">
            <For each={CLI_EVENT_JSON_SECTIONS}>
              {(section) => (
                <div class="mcp-stack" style="gap: 6px;">
                  <code class="mcp-schema-name">{section.name}</code>
                  <ul class="mcp-body mcp-schema-fields list-disc space-y-1 pl-5 text-muted-foreground">
                    <For each={section.fields}>
                      {(field) => <li>{inlineCodeFromTicks(field)}</li>}
                    </For>
                  </ul>
                </div>
              )}
            </For>
          </div>
        </div>

        {/* Quality tips */}
        <div class="mcp-stack" style="gap: 10px;">
          <h3 class="mcp-subsection-title">Quality Tips</h3>
          <p class="mcp-body text-muted-foreground">
            Richer event data produces much better listings. Aim to fill as many fields as possible:
          </p>
          <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
            <For each={CLI_PUBLISH_QUALITY_TIPS}>
              {(tip) => <li>{tip}</li>}
            </For>
          </ul>
        </div>

        {/* Quality audit */}
        <div class="mcp-stack" style="gap: 10px;">
          <h3 class="mcp-subsection-title">Quality Audit</h3>
          <p class="mcp-body text-muted-foreground">
            {CLI_AUDIT_DESCRIPTION}
          </p>
          <div class="mcp-table-wrap">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Section</TableHead>
                  <TableHead>Required</TableHead>
                  <TableHead>Checks</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <For each={CLI_AUDIT_CHECKS}>
                  {(check) => (
                    <TableRow>
                      <TableCell class="font-mono text-xs">{check.section}</TableCell>
                      <TableCell>{inlineCodeFromTicks(check.required)}</TableCell>
                      <TableCell class="text-muted-foreground">{inlineCodeFromTicks(check.checks)}</TableCell>
                    </TableRow>
                  )}
                </For>
              </TableBody>
            </Table>
          </div>
          <p class="mcp-body text-muted-foreground" style="font-size: 13px;">
            Example audit output:
          </p>
          <CodeSnippet
            lang="text"
            code={CLI_AUDIT_EXAMPLE}
            label="Audit findings example"
            copyable={false}
            runWithoutScrollJump={props.runWithoutScrollJump}
          />
          <p class="mcp-body text-muted-foreground" style="font-size: 13px;">
            {inlineCodeFromTicks(CLI_AUDIT_JSON_NOTE)}
          </p>
        </div>

        {/* Flags & media types */}
        <div class="mcp-stack" style="gap: 10px;">
          <h3 class="mcp-subsection-title">Flags</h3>
          <div class="mcp-table-wrap">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Flag</TableHead>
                  <TableHead>Description</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <For each={CLI_PUBLISH_FLAGS}>
                  {(row) => (
                    <TableRow>
                      <TableCell class="font-mono text-xs">{row.flag}</TableCell>
                      <TableCell class="text-muted-foreground">{row.description}</TableCell>
                    </TableRow>
                  )}
                </For>
              </TableBody>
            </Table>
          </div>

          {/* Supported media types */}
          <h3 class="mcp-subsection-title">Supported file types</h3>
          <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
            <For each={CLI_PUBLISH_MEDIA_TYPES}>
              {(point) => <li>{inlineCodeFromTicks(point)}</li>}
            </For>
          </ul>
        </div>
      </div>
    </section>
    </Show>

    {/* Search */}
    <Show when={props.activeSection() === "cli-search"}>
    <section id="cli-search">
      <SectionTitleRow title="Search" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
      <div class="mcp-section-surface space-y-4">
        <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
          <For each={CLI_SEARCH_POINTS}>
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>
        <CodeSnippet
          lang="bash"
          code={CLI_SEARCH_EXAMPLE}
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
      </div>
    </section>
    </Show>

    {/* Drafts */}
    <Show when={props.activeSection() === "cli-drafts"}>
    <section id="cli-drafts">
      <SectionTitleRow title="Drafts" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
      <div class="mcp-section-surface space-y-4">
        <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
          <For each={CLI_DRAFTS_POINTS}>
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>
        <CodeSnippet
          lang="bash"
          code={`# List all drafts\nlocalpulse drafts\n\n# Filter by status\nlocalpulse drafts --status failed\n\n# Structured JSON output with counts\n${CLI_DRAFTS_EXAMPLE}`}
          runWithoutScrollJump={props.runWithoutScrollJump}
        />

        {/* Exit codes */}
        <h3 class="mcp-subsection-title">Exit codes</h3>
        <div class="mcp-table-wrap">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Code</TableHead>
                <TableHead>Meaning</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <For each={CLI_EXIT_CODES}>
                {(row) => (
                  <TableRow>
                    <TableCell class="font-mono text-xs">{row.code}</TableCell>
                    <TableCell class="text-muted-foreground">{row.meaning}</TableCell>
                  </TableRow>
                )}
              </For>
            </TableBody>
          </Table>
        </div>
      </div>
    </section>
    </Show>

    {/* Edit */}
    <Show when={props.activeSection() === "cli-edit"}>
    <section id="cli-edit">
      <SectionTitleRow title="Edit" prevSection={props.prevSection()} nextSection={props.nextSection()} onNavigate={props.setActiveSection} />
      <div class="mcp-section-surface space-y-6">
        <p class="mcp-body text-muted-foreground">
          {inlineCodeFromTicks("Edit published events via the REST API using your CLI token. First fetch the editable fields to see current values, then send a `PATCH` with only the fields you want to change.")}
        </p>

        <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
          <For each={CLI_EDIT_POINTS}>
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>

        {/* Examples */}
        <div class="mcp-stack" style="gap: 10px;">
          <h3 class="mcp-subsection-title">Examples</h3>
          <CodeSnippet
            lang="bash"
            code={`# Fetch current editable fields\n${CLI_EDIT_EXAMPLES.editable}\n\n# Update event fields\n${CLI_EDIT_EXAMPLES.patchEvent}`}
            runWithoutScrollJump={props.runWithoutScrollJump}
          />
        </div>

        {/* Event fields table */}
        <div class="mcp-stack" style="gap: 10px;">
          <h3 class="mcp-subsection-title">Event Fields</h3>
          <p class="mcp-body text-muted-foreground">
            {inlineCodeFromTicks("Send any subset of these fields in a `PATCH /api/events/<poster_id>` request. Only provided fields are updated.")}
          </p>
          <div class="mcp-table-wrap">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Field</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Constraint</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <For each={CLI_EDIT_EVENT_FIELDS}>
                  {(row) => (
                    <TableRow>
                      <TableCell class="font-mono text-xs">{row.field}</TableCell>
                      <TableCell>{row.type}</TableCell>
                      <TableCell class="text-muted-foreground">{row.constraint}</TableCell>
                    </TableRow>
                  )}
                </For>
              </TableBody>
            </Table>
          </div>
        </div>

      </div>
    </section>
    </Show>
  </>
);
