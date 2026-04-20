/**
 * Shared primitives used by both MCP and CLI doc sections on the /dev page.
 * Consumers: `./mcp/McpDocSections.tsx`, `./cli/CliDocSections.tsx`, `./DevDocs.tsx`.
 */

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
import { Button } from "@/design-system/primitives/Button";
import {
  QUADRANT_META,
  type CodeLang,
  type HowToRecipe,
  type NavItem,
  type NavSectionId,
  type QuadrantId,
} from "@/content/devdocs/types";
import { CopyIcon } from "@/components/icons";
import type { CliTokenRecord } from "@/lib/api/mcp";
import { copyMcpText } from "./mcp/copyMcpText";

// ---------------------------------------------------------------------------
// Text helpers
// ---------------------------------------------------------------------------

export const asYamlList = (items: string[]): string =>
  items.map((item) => `- ${item}`).join("\n");

const INLINE_MD_PATTERN = /`([^`]+)`|\*\*([\s\S]+?)\*\*/g;

/**
 * Renders lightweight inline markdown: `code` via <code> and **bold** via
 * <strong>, including bold that wraps `code` (nested). Authors use both
 * idioms in the same string across `mcpContent.ts` / `cliContent.ts`.
 */
const renderInlineMarkdown = (text: string): (JSX.Element | string)[] => {
  const nodes: (JSX.Element | string)[] = [];
  let lastIndex = 0;
  for (const match of text.matchAll(INLINE_MD_PATTERN)) {
    const start = match.index ?? 0;
    if (start > lastIndex) nodes.push(text.slice(lastIndex, start));
    if (match[1] !== undefined) {
      nodes.push(<code>{match[1]}</code>);
    } else if (match[2] !== undefined) {
      nodes.push(<strong>{renderInlineMarkdown(match[2])}</strong>);
    }
    lastIndex = start + match[0].length;
  }
  if (lastIndex < text.length) nodes.push(text.slice(lastIndex));
  return nodes;
};

export const inlineCodeFromTicks = (text: string): JSX.Element => (
  <>{renderInlineMarkdown(text)}</>
);

// ---------------------------------------------------------------------------
// CodeSnippet — syntax-highlighted code block with optional copy button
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
// TokenSetupContent — CLI token creation + management UI inside the modal.
// MCP-adjacent because the token is for CLI auth, but lives here with the
// other primitives because the modal is mounted in the page shell
// (`DevDocs.tsx`) and uses the shared `CodeSnippet` primitive.
// ---------------------------------------------------------------------------

type TokenSetupContentProps = {
  isAuthenticated: Accessor<boolean>;
  loading: Accessor<boolean>;
  createToken: () => Promise<void>;
  newToken: Accessor<string | null>;
  tokens: Accessor<CliTokenRecord[]>;
  error: Accessor<string | null>;
  revokeToken: (token: CliTokenRecord) => Promise<void>;
  revokingTokenId: Accessor<string | null>;
  formatTokenExpiry: (expiresAt: string | null) => string;
  runWithoutScrollJump: (action: () => void) => void;
};

export const TokenSetupContent = (props: TokenSetupContentProps) => {
  // When `createCliToken` succeeds but the follow-up `listCliTokens`
  // call fails (network hiccup, quota query error, etc.), `tokens()`
  // stays empty/stale — the inline row that normally carries the
  // freshly-minted plaintext never renders, and the backend won't
  // return the secret a second time. Mirror the plaintext into a
  // standalone fallback panel whenever the secret isn't already
  // reachable via a matching row so the operator can still copy it.
  const newTokenInList = createMemo(() => {
    const secret = props.newToken();
    if (!secret) return false;
    return props
      .tokens()
      .some((t) => secret.startsWith(`${t.token_prefix}_`));
  });
  const copyNewTokenSecret = () => {
    const secret = props.newToken();
    if (!secret) return;
    props.runWithoutScrollJump(() => {
      void copyMcpText(secret, "CLI token copied.");
    });
  };

  return (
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

      <Show when={props.newToken() && !newTokenInList()}>
        <section class="mcp-token-row" data-testid="cli-token-new-fallback">
          <div class="mcp-token-row__main">
            <div class="mcp-token-row__name">New CLI token</div>
            <div class="mcp-token-row__secret-line">
              <button
                type="button"
                class="mcp-token-row__copy"
                aria-label="Copy CLI token"
                title="Copy CLI token"
                onClick={copyNewTokenSecret}
              >
                <CopyIcon size={14} />
              </button>
              <code class="mcp-token-row__secret">{props.newToken()}</code>
            </div>
            <p class="mcp-token-row__notice">
              Token secret shown once — copy it now. Reload the page once
              you have it stored; the list metadata will refresh.
            </p>
          </div>
        </section>
      </Show>

      <Show when={props.tokens().length > 0}>
        <section class="space-y-3">
          <header class="mcp-token-list-header">
            <h3 class="mcp-token-list-title">Active tokens</h3>
            <span class="mcp-token-list-count">
              {props.tokens().length} active
            </span>
          </header>
          <ul class="mcp-token-list">
            <For each={props.tokens()}>
              {(token) => {
                // A row carries plaintext only when that token was just
                // minted in this dialog session — otherwise `newToken()`
                // is null or belongs to a different prefix.
                const plaintextForRow = createMemo(() => {
                  const secret = props.newToken();
                  if (!secret) return null;
                  if (!secret.startsWith(`${token.token_prefix}_`)) return null;
                  return secret;
                });
                const handleCopySecret = () => {
                  const secret = plaintextForRow();
                  if (!secret) return;
                  props.runWithoutScrollJump(() => {
                    void copyMcpText(secret, "CLI token copied.");
                  });
                };
                return (
                  <li class="mcp-token-row">
                    <div class="mcp-token-row__main">
                      <div class="mcp-token-row__name" title={token.name}>
                        {token.name}
                      </div>
                      <div class="mcp-token-row__secret-line">
                        <Show
                          when={plaintextForRow()}
                          fallback={
                            <span class="mcp-token-row__prefix">
                              {token.token_prefix}
                            </span>
                          }
                        >
                          {(secret) => (
                            <>
                              <button
                                type="button"
                                class="mcp-token-row__copy"
                                aria-label="Copy CLI token"
                                title="Copy CLI token"
                                onClick={handleCopySecret}
                              >
                                <CopyIcon size={14} />
                              </button>
                              <code class="mcp-token-row__secret">
                                {secret()}
                              </code>
                            </>
                          )}
                        </Show>
                      </div>
                      <Show when={plaintextForRow()}>
                        <p class="mcp-token-row__notice">
                          Token secret shown once — copy it now.
                        </p>
                      </Show>
                      <dl class="mcp-token-row__meta">
                        <div class="mcp-token-row__meta-item">
                          <dt>Created</dt>
                          <dd>{props.formatTokenExpiry(token.created_at)}</dd>
                        </div>
                        <div class="mcp-token-row__meta-item">
                          <dt>Expires</dt>
                          <dd>{props.formatTokenExpiry(token.expires_at)}</dd>
                        </div>
                        <div class="mcp-token-row__meta-item">
                          <dt>Last used</dt>
                          <dd>
                            {token.last_used_at
                              ? props.formatTokenExpiry(token.last_used_at)
                              : "Never"}
                          </dd>
                        </div>
                      </dl>
                    </div>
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
                        : "Revoke"}
                    </button>
                  </li>
                );
              }}
            </For>
          </ul>
        </section>
      </Show>

      <Show when={props.error()}>
        <p class="mcp-body text-error-foreground">{props.error()}</p>
      </Show>
    </div>
  </Show>
  );
};

// ---------------------------------------------------------------------------
// ResponseBlock — labeled code block for illustrative output (MCP tool
// responses or CLI stdout). Same shiki pipeline as CodeSnippet.
// ---------------------------------------------------------------------------

export const ResponseBlock = (props: {
  code: string;
  label?: string;
  heading?: string;
  lang?: CodeLang;
  runWithoutScrollJump: (action: () => void) => void;
}) => (
  <div class="mcp-response-block">
    <div class="mcp-response-label" aria-hidden="true">
      {props.heading ?? "Response"}
    </div>
    <CodeSnippet
      code={props.code}
      label={props.label ?? props.heading ?? "Response"}
      lang={props.lang ?? "json"}
      copyable={false}
      runWithoutScrollJump={props.runWithoutScrollJump}
    />
  </div>
);

// ---------------------------------------------------------------------------
// QuadrantGroupHeader — sidebar nav divider introducing a quadrant's links.
// Non-interactive; label only. Used exclusively in the sidebar — the main
// content area does not re-badge sections, the quadrant label carries the
// signal once in the sidebar.
// ---------------------------------------------------------------------------

export const QuadrantGroupHeader = (props: { quadrant: QuadrantId }) => (
  <li class="mcp-quadrant-group-header" aria-hidden="true">
    {QUADRANT_META[props.quadrant].label}
  </li>
);

// ---------------------------------------------------------------------------
// TutorialStep — ordered step wrapper for linear tutorial rendering. Matches
// the existing `.mcp-quickstart-item` look but with a dedicated class so the
// quickstart markup can be retired.
// ---------------------------------------------------------------------------

export const TutorialStep = (props: {
  index: number;
  title: string;
  children: JSX.Element;
}) => (
  <li class="mcp-tutorial-step">
    <span class="mcp-tutorial-step-index" aria-hidden="true">
      {props.index}.
    </span>
    <div class="mcp-tutorial-step-content">
      <h3 class="mcp-tutorial-step-title">{props.title}</h3>
      <div class="mcp-tutorial-step-body">{props.children}</div>
    </div>
  </li>
);

// ---------------------------------------------------------------------------
// AgentStep — annotated command + outcome + why line for the "Have an agent
// publish for you" tutorial. Each step shows what the agent runs, what it
// reads back, and why that step works without explicit prompting.
// ---------------------------------------------------------------------------

export const AgentStep = (props: {
  index: number;
  command: string;
  outcome: string;
  why: string;
  runWithoutScrollJump: (action: () => void) => void;
}) => (
  <li class="mcp-agent-step">
    <div class="mcp-agent-step-header">
      <span class="mcp-agent-step-index" aria-hidden="true">
        {props.index}.
      </span>
      <CodeSnippet
        code={props.command}
        label={`agent step ${props.index}`}
        lang="bash"
        runWithoutScrollJump={props.runWithoutScrollJump}
      />
    </div>
    <div class="mcp-agent-step-body">
      <p class="mcp-agent-step-outcome">
        <span class="mcp-agent-step-label">Agent reads:</span>{" "}
        {inlineCodeFromTicks(props.outcome)}
      </p>
      <p class="mcp-agent-step-why">
        <span class="mcp-agent-step-label">Why it works:</span>{" "}
        {inlineCodeFromTicks(props.why)}
      </p>
    </div>
  </li>
);

// ---------------------------------------------------------------------------
// SectionTitleRow — h2 title with inline prev/next section nav
// ---------------------------------------------------------------------------

type SectionTitleRowProps = {
  title: string;
  prevSection: NavItem | null;
  nextSection: NavItem | null;
  onNavigate: (id: NavSectionId) => void;
};

export const SectionTitleRow = (props: SectionTitleRowProps) => (
  <div class="mcp-section-title-row">
    <h2 class="mcp-section-title">{props.title}</h2>
    <nav class="mcp-inline-nav" aria-label="Section navigation">
      <Show when={props.prevSection}>
        {(prev) => (
          <button class="mcp-prev-next-btn" onClick={() => props.onNavigate(prev().id)}>
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" width="14" height="14"><path stroke-linecap="round" stroke-linejoin="round" d="M15.75 19.5 8.25 12l7.5-7.5" /></svg>
            <span class="mcp-prev-next-label">{prev().label}</span>
          </button>
        )}
      </Show>
      <Show when={props.nextSection}>
        {(next) => (
          <button class="mcp-prev-next-btn" onClick={() => props.onNavigate(next().id)}>
            <span class="mcp-prev-next-label">{next().label}</span>
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" width="14" height="14"><path stroke-linecap="round" stroke-linejoin="round" d="m8.25 4.5 7.5 7.5-7.5 7.5" /></svg>
          </button>
        )}
      </Show>
    </nav>
  </div>
);

// ---------------------------------------------------------------------------
// HowToSection — shared renderer for "How-to" quadrant sections. Takes a
// recipe, a gate predicate (is this section active?), and the prev/next nav
// accessors. Used by both MCP and CLI how-to nav items.
// ---------------------------------------------------------------------------

export const HowToSection = (props: {
  recipe: HowToRecipe;
  activeSection: Accessor<NavSectionId>;
  prevSection: Accessor<NavItem | null>;
  nextSection: Accessor<NavItem | null>;
  setActiveSection: (id: NavSectionId) => void;
  runWithoutScrollJump: (action: () => void) => void;
}) => (
  <Show when={props.activeSection() === props.recipe.id}>
    <section id={props.recipe.id}>
      <SectionTitleRow
        title={props.recipe.title}
        prevSection={props.prevSection()}
        nextSection={props.nextSection()}
        onNavigate={props.setActiveSection}
      />
      <div class="mcp-section-surface space-y-4">
        <p class="mcp-body text-muted-foreground">
          <strong>Goal:</strong> {inlineCodeFromTicks(props.recipe.goal)}
        </p>
        <CodeSnippet
          code={props.recipe.code}
          label={props.recipe.title}
          lang="bash"
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
        <Show when={props.recipe.verify}>
          {(verify) => (
            <p class="mcp-body text-muted-foreground text-sm">
              {inlineCodeFromTicks(verify())}
            </p>
          )}
        </Show>
      </div>
    </section>
  </Show>
);
