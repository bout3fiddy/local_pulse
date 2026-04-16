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
import { Button } from "@design-system/components/solidui/button";
import {
  type CodeLang,
  type NavItem,
  type NavSectionId,
} from "@/content/mcp/referenceContent";
import type { CliTokenRecord } from "@/lib/api/mcp";
import { copyMcpText } from "./mcp/copyMcpText";

// ---------------------------------------------------------------------------
// Text helpers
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
