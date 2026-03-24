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
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@design-system/components/solidui/accordion";
import { Button } from "@design-system/components/solidui/button";
import {
  Callout,
  CalloutContent,
  CalloutTitle,
} from "@design-system/components/solidui/callout";
import { Card, CardContent } from "@design-system/components/solidui/card";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@design-system/components/solidui/collapsible";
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
  ADVANCED_USE_CASE_POINTS,
  ADVANCED_USE_CASE_SUMMARY,
  AUTHENTICATION_POINTS,
  type CodeLang,
  ERROR_POINTS,
  FAQ_ACCORDION_ITEMS,
  LIMIT_ROWS,
  MESSAGE_ENVELOPE_EXAMPLE,
  NAV_ITEMS,
  OVERVIEW_AT_A_GLANCE,
  OVERVIEW_USAGE_EXAMPLES,
  QUICKSTART_SNIPPETS,
  SECURITY_POINTS,
  type SnippetKey,
  STARTUP_CHECKLIST_POINTS,
  TOOL_DOCS,
  TRANSPORT_POINTS,
  WORKFLOW_SNIPPETS,
  CLI_INSTALL_POINTS,
  CLI_AUTH_POINTS,
  CLI_INGEST_MODES,
  CLI_INGEST_RESEARCH_SECTIONS,
  CLI_INGEST_FLAGS,
  CLI_INGEST_EXAMPLES,
  CLI_SEARCH_POINTS,
  CLI_SEARCH_EXAMPLE,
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
          {copied() ? "Copied!" : "Copy"}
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
        <p class="mcp-body">
          Copy these CLI environment variables directly. Token secrets are only
          available at creation time in this browser session.
        </p>
        <div class="flex items-center justify-between gap-2">
          <h4 class="text-sm font-medium text-foreground">Your CLI token</h4>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={!props.canRevealFullSecret()}
            onClick={() =>
              props.runWithoutScrollJump(() =>
                props.setShowSecretToken((current) => !current),
              )
            }
          >
            {props.showSecretToken() ? "Hide" : "Show"}
          </Button>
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
        <CodeSnippet
          code={props.tokenEnvExample()}
          label="Export CLI environment variables"
          lang="bash"
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
        <Show when={props.newToken()}>
          <p class="text-sm text-muted-foreground">
            New token generated. Save it now; plaintext is only shown once.
          </p>
        </Show>
        <Show when={!props.newToken() && props.tokens().length > 0}>
          <p class="text-sm text-muted-foreground">
            Active token metadata is listed below. Secrets are never returned
            again from metadata endpoints.
          </p>
        </Show>
      </section>

      <Show when={props.tokens().length > 0}>
        <section class="space-y-3">
          <h4 class="mcp-subsection-title">Active CLI token metadata</h4>
          <div class="grid gap-3">
            <For each={props.tokens()}>
              {(token) => (
                <Card class="mcp-token-meta-card">
                  <CardContent class="mcp-token-meta-content">
                    <div class="flex items-center justify-between gap-3">
                      <p class="mcp-token-meta-name">{token.name}</p>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={
                          props.revokingTokenId() === token.id ||
                          props.loading()
                        }
                        onClick={() =>
                          props.runWithoutScrollJump(() => {
                            void props.revokeToken(token);
                          })
                        }
                      >
                        {props.revokingTokenId() === token.id
                          ? "Revoking\u2026"
                          : "Revoke"}
                      </Button>
                    </div>
                    <dl class="mcp-token-meta-list">
                      <div class="mcp-token-meta-row">
                        <dt>Prefix</dt>
                        <dd class="font-mono text-sm">{token.token_prefix}</dd>
                      </div>
                      <div class="mcp-token-meta-row">
                        <dt>Expires</dt>
                        <dd>{props.formatTokenExpiry(token.expires_at)}</dd>
                      </div>
                    </dl>
                  </CardContent>
                </Card>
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
// McpDocSections — the main documentation body rendered inside <main>
// ---------------------------------------------------------------------------

export type McpDocSectionsProps = {
  activeSection: Accessor<string>;
  setActiveSection: (id: string) => void;
  activeSnippet: Accessor<SnippetKey>;
  setActiveSnippet: (key: SnippetKey) => void;
  deployment: Accessor<McpDeploymentInfo>;
  serverUrl: Accessor<string>;
  envExample: Accessor<string>;
  mobileContentsOpen: Accessor<boolean>;
  setMobileContentsOpen: (value: boolean) => void;
  transportEnvelopeOpen: Accessor<boolean>;
  setTransportEnvelopeOpen: (
    value: boolean | ((prev: boolean) => boolean),
  ) => boolean;
  startupChecklistOpen: Accessor<boolean>;
  setStartupChecklistOpen: (
    value: boolean | ((prev: boolean) => boolean),
  ) => boolean;
  runWithoutScrollJump: (action: () => void) => void;
};

export const McpDocSections = (props: McpDocSectionsProps) => (
  <>
    <div class="mb-5 md:hidden">
      <Collapsible
        open={props.mobileContentsOpen()}
        onOpenChange={props.setMobileContentsOpen}
      >
        <CollapsibleTrigger class="inline-flex h-10 w-full items-center justify-between gap-2 border border-input px-4 py-2 text-sm font-medium text-foreground ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2">
          Contents
          <span class="text-xs text-muted-foreground">
            {props.mobileContentsOpen() ? "Hide" : "Show"}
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
                      class={`mcp-sidebar-link block px-2 py-1.5 text-sm ${
                        props.activeSection() === item.id
                          ? "mcp-sidebar-link-active"
                          : ""
                      }`}
                      aria-current={
                        props.activeSection() === item.id
                          ? "location"
                          : undefined
                      }
                      onClick={() => {
                        props.setActiveSection(item.id);
                        props.setMobileContentsOpen(false);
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

    <section id="overview" class="mcp-doc-section">
      <h2 class="mcp-section-title">Overview</h2>
      <p class="mcp-body">
        Local Pulse MCP exposes read-only event discovery
        through JSON-RPC on Streamable HTTP.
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
        <p class="mcp-body">
          MCP calls are public and read-only. Use the <code>lp</code> CLI with
          <code> LP_TOKEN </code> for authenticated event submission and
          run-status polling.
        </p>
        <div class="space-y-4">
          <h3 class="mcp-subsection-title">Usage examples</h3>
          <Tabs defaultValue={OVERVIEW_USAGE_EXAMPLES[0]?.heading ?? "search"}>
            <TabsList class="mcp-quickstart-tabs h-auto w-full flex-wrap justify-start gap-0 p-0">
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
                  <div class="space-y-3 pt-3">
                    <p class="mcp-body">{example.purpose}</p>
                    <p class="mcp-body text-muted-foreground text-sm">Prompt to paste into your AI Agent:</p>
                    <CodeSnippet
                      code={example.prompt}
                      label={`${example.heading} prompt`}
                      lang="text"
                      runWithoutScrollJump={props.runWithoutScrollJump}
                    />
                    <p class="mcp-body text-sm font-medium">Typical agent flow:</p>
                    <ol class="list-decimal space-y-2 pl-5 mcp-body text-muted-foreground">
                      <For each={example.agentActions}>
                        {(step) => <li>{inlineCodeFromTicks(step)}</li>}
                      </For>
                    </ol>
                    <p class="mcp-body text-muted-foreground text-sm">{example.aftermath}</p>
                  </div>
                </TabsContent>
              )}
            </For>
          </Tabs>
        </div>
        <Collapsible>
          <CollapsibleTrigger
            as={Button}
            variant="outline"
            class="mcp-toggle-button"
          >
            Show advanced use cases
          </CollapsibleTrigger>
          <CollapsibleContent class="space-y-3 pt-3">
            <p class="mcp-body">{ADVANCED_USE_CASE_SUMMARY}</p>
            <ol class="list-decimal space-y-2 pl-5 mcp-body text-muted-foreground">
              <For each={ADVANCED_USE_CASE_POINTS}>
                {(point) => <li>{inlineCodeFromTicks(point)}</li>}
              </For>
            </ol>
          </CollapsibleContent>
        </Collapsible>
      </div>
    </section>

    <section id="quickstart" class="mcp-doc-section">
      <h2 class="mcp-section-title">Quickstart</h2>
      <p class="mcp-body">Use this order for first-time setup.</p>
      <div class="mcp-section-surface space-y-5">
        <ol class="mcp-quickstart-list mcp-body text-muted-foreground">
          <li class="mcp-quickstart-item">
            <span class="mcp-quickstart-step-index" aria-hidden="true">
              1.
            </span>
            <div class="mcp-quickstart-step-content">
              Deployment detected: <code>{props.deployment().label}</code>. Set
              the MCP endpoint to <code>{props.serverUrl()}</code>.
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
              Read calls are public. Use <code>lp ingest</code> and{" "}
              <code>lp status</code> for authenticated submission and polling.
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

    <section id="auth" class="mcp-doc-section">
      <h2 class="mcp-section-title">Authentication</h2>
      <p class="mcp-body">{inlineCodeFromTicks(AUTHENTICATION_POINTS[0])}</p>
      <div class="mcp-section-surface space-y-4">
        <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
          <For each={AUTHENTICATION_POINTS.slice(1)}>
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>
      </div>
    </section>

    <section id="transport" class="mcp-doc-section">
      <h2 class="mcp-section-title">Transport Protocol</h2>
      <div class="mcp-section-surface space-y-4">
        <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
          <For
            each={TRANSPORT_POINTS(props.deployment().label, props.serverUrl())}
          >
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>

        <div class="space-y-3">
          <Button
            type="button"
            variant="outline"
            class="mcp-toggle-button inline-flex h-10 items-center justify-center gap-2 border border-input px-4 py-2 text-sm font-medium text-foreground ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
            aria-expanded={props.transportEnvelopeOpen()}
            onClick={() =>
              props.runWithoutScrollJump(() =>
                props.setTransportEnvelopeOpen((current) => !current),
              )
            }
          >
            {props.transportEnvelopeOpen()
              ? "Hide message envelope example"
              : "Show message envelope example"}
          </Button>
          <Show when={props.transportEnvelopeOpen()}>
            <div class="mt-2">
              <CodeSnippet
                code={MESSAGE_ENVELOPE_EXAMPLE}
                label="Message envelope"
                lang="json"
                runWithoutScrollJump={props.runWithoutScrollJump}
              />
            </div>
          </Show>
        </div>
      </div>
    </section>

    <section id="tools" class="mcp-doc-section">
      <h2 class="mcp-section-title">Tool Reference</h2>
      <p class="mcp-body">
        Complete MCP v1 tool catalog. Start with the matrix, then expand details
        per tool.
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
                    <TableCell class="break-words">public</TableCell>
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
              <AccordionItem
                value={tool.name}
                class="mcp-connected-item overflow-hidden"
              >
                <AccordionTrigger
                  class="mcp-connected-trigger px-4 py-3 text-left hover:no-underline"
                  onPointerDown={(e) => e.preventDefault()}
                >
                  <div class="mcp-tool-trigger-row flex flex-wrap items-center gap-3">
                    <code class="mcp-tool-name mcp-tool-trigger-name font-semibold">
                      {tool.name}
                    </code>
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
                        runWithoutScrollJump={props.runWithoutScrollJump}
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
                        runWithoutScrollJump={props.runWithoutScrollJump}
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

    <section id="workflows" class="mcp-doc-section">
      <h2 class="mcp-section-title">Workflow Recipes</h2>
      <div class="mcp-section-surface space-y-4">
        <div class="grid gap-5">
          <For each={WORKFLOW_SNIPPETS}>
            {(workflow, index) => (
              <div
                class={`space-y-4 ${index() === 0 ? "" : "border-t border-border pt-6"}`}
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
              "Use `lp ingest --generate-skeleton` to get the research payload template before preparing CLI inputs.",
            )}
          </li>
          <li>
            {inlineCodeFromTicks(
              "Use read-only MCP tools to gather context, but hand off the actual submission to `lp ingest`.",
            )}
          </li>
          <li>
            {inlineCodeFromTicks(
              "Poll ownership-scoped status with `lp status <run_id>` after a successful upload.",
            )}
          </li>
        </ul>
      </div>
    </section>

    <section id="limits" class="mcp-doc-section">
      <h2 class="mcp-section-title">Limits &amp; Constraints</h2>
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
                      <code class="break-all sm:break-normal">
                        {limit.parameter}
                      </code>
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

    <section id="errors" class="mcp-doc-section">
      <h2 class="mcp-section-title">Errors &amp; Troubleshooting</h2>
      <div class="mcp-section-surface space-y-4">
        <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
          <For each={ERROR_POINTS}>
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>

        <div class="space-y-3">
          <Button
            type="button"
            variant="outline"
            class="mcp-toggle-button inline-flex h-10 items-center justify-center gap-2 border border-input px-4 py-2 text-sm font-medium text-foreground ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
            aria-expanded={props.startupChecklistOpen()}
            onClick={() =>
              props.runWithoutScrollJump(() =>
                props.setStartupChecklistOpen((current) => !current),
              )
            }
          >
            {props.startupChecklistOpen()
              ? "Hide common startup issues"
              : "Show common startup issues"}
          </Button>
          <Show when={props.startupChecklistOpen()}>
            <div class="mt-2">
              <Callout variant="default">
                <CalloutTitle class="mcp-callout-title">
                  Startup checklist
                </CalloutTitle>
                <CalloutContent class="mcp-callout-content">
                  <ul class="list-disc space-y-2 pl-5 mcp-body">
                    <For each={STARTUP_CHECKLIST_POINTS}>
                      {(point) => <li>{inlineCodeFromTicks(point)}</li>}
                    </For>
                  </ul>
                </CalloutContent>
              </Callout>
            </div>
          </Show>
        </div>
      </div>
    </section>

    <section id="security" class="mcp-doc-section">
      <h2 class="mcp-section-title">Security Model</h2>
      <div class="mcp-section-surface">
        <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
          <For each={SECURITY_POINTS}>
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>
      </div>
    </section>

    <section id="faq" class="mcp-doc-section">
      <h2 class="mcp-section-title">FAQ</h2>
      <div class="mcp-section-surface">
        <Accordion collapsible class="mcp-connected-accordion w-full">
          <For each={FAQ_ACCORDION_ITEMS}>
            {(item) => (
              <AccordionItem
                value={item.id}
                class="mcp-connected-item overflow-hidden"
              >
                <AccordionTrigger class="mcp-connected-trigger mcp-faq-trigger px-4 py-3 hover:no-underline">
                  {item.question}
                </AccordionTrigger>
                <AccordionContent class="mcp-connected-content mcp-body px-4 pb-4 text-muted-foreground">
                  {item.answer}
                </AccordionContent>
              </AccordionItem>
            )}
          </For>
        </Accordion>
      </div>
    </section>
  </>
);

// ---------------------------------------------------------------------------
// CLI Documentation Sections
// ---------------------------------------------------------------------------

type CliDocSectionsProps = {
  runWithoutScrollJump: (action: () => void) => void;
};

export const CliDocSections = (props: CliDocSectionsProps) => (
  <>
    {/* Intro */}
    <p class="mcp-body text-muted-foreground mb-4">
      {inlineCodeFromTicks("The `lp` CLI handles event poster ingestion and search from your terminal. It talks to the same production API as the website.")}
    </p>

    {/* Install */}
    <section id="cli-install" class="mcp-doc-section">
      <h2 class="mcp-section-title">Install</h2>
      <div class="mcp-section-surface space-y-4">
        <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
          <For each={CLI_INSTALL_POINTS}>
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>
        <CodeSnippet
          lang="bash"
          code={"# Install Bun (if needed)\ncurl -fsSL https://bun.sh/install | bash\n\n# Clone and link the CLI\ngit clone https://github.com/bout3fiddy/local_pulse.git\ncd local_pulse/packages/lp-cli && bun link"}
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
      </div>
    </section>

    {/* Authentication */}
    <section id="cli-auth" class="mcp-doc-section">
      <h2 class="mcp-section-title">Authentication</h2>
      <div class="mcp-section-surface space-y-4">
        <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
          <For each={CLI_AUTH_POINTS}>
            {(point) => <li>{inlineCodeFromTicks(point)}</li>}
          </For>
        </ul>
        <CodeSnippet
          lang="bash"
          code={"# Login with a token\nlp auth login --token lp_cli_<uuid>_<secret>\n\n# Or login interactively\nlp auth login\n\n# Logout\nlp auth logout"}
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
      </div>
    </section>

    {/* Ingest */}
    <section id="cli-ingest" class="mcp-doc-section">
      <h2 class="mcp-section-title">Ingest</h2>
      <div class="mcp-section-surface space-y-6">
        <p class="mcp-body text-muted-foreground">
          {inlineCodeFromTicks("`lp ingest` submits event posters with a structured research payload. By default it creates a draft for review; use `--force` to submit directly.")}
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
              <For each={CLI_INGEST_MODES}>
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
        <div class="space-y-3">
          <h3 class="mcp-subsection-title">Examples</h3>
          <CodeSnippet
            lang="bash"
            code={`# Generate a research payload template\n${CLI_INGEST_EXAMPLES.skeleton}\n\n# Submit as draft (default — review on dashboard)\n${CLI_INGEST_EXAMPLES.draft}\n\n# Submit directly to ingestion pipeline\n${CLI_INGEST_EXAMPLES.force}\n\n# Validate inputs without uploading\n${CLI_INGEST_EXAMPLES.dryRun}`}
            runWithoutScrollJump={props.runWithoutScrollJump}
          />
        </div>

        {/* Research payload schema */}
        <div class="space-y-3">
          <h3 class="mcp-subsection-title">Research Payload Schema</h3>
          <p class="mcp-body text-muted-foreground">
            {inlineCodeFromTicks("The `--research` flag accepts a JSON file with five optional sections. Run `lp ingest --generate-skeleton` for a complete template.")}
          </p>
          <Accordion multiple={false} collapsible class="mcp-connected-accordion">
            <For each={CLI_INGEST_RESEARCH_SECTIONS}>
              {(section) => (
                <AccordionItem value={section.name} class="mcp-connected-item overflow-hidden">
                  <AccordionTrigger class="mcp-connected-trigger px-4 py-3 hover:no-underline font-mono text-sm">
                    {section.name}
                  </AccordionTrigger>
                  <AccordionContent class="mcp-connected-content px-4 pb-4">
                    <ul class="mcp-body list-disc space-y-1 pl-5 text-muted-foreground">
                      <For each={section.fields}>
                        {(field) => <li>{inlineCodeFromTicks(field)}</li>}
                      </For>
                    </ul>
                  </AccordionContent>
                </AccordionItem>
              )}
            </For>
          </Accordion>
        </div>

        {/* Override flags */}
        <div class="space-y-3">
          <h3 class="mcp-subsection-title">Override Flags</h3>
          <p class="mcp-body text-muted-foreground">
            CLI flags take precedence over research payload values.
          </p>
          <div class="mcp-table-wrap">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Flag</TableHead>
                  <TableHead>Description</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <For each={CLI_INGEST_FLAGS}>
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
        </div>
      </div>
    </section>

    {/* Search */}
    <section id="cli-search" class="mcp-doc-section">
      <h2 class="mcp-section-title">Search</h2>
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
  </>
);
