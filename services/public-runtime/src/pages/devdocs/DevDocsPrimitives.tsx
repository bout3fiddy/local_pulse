/**
 * Shared primitives used by both MCP and CLI doc sections on the /dev page.
 */

import {
  createMemo,
  createResource,
  createSignal,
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
import { copyMcpText } from "./mcp/copyMcpText";

export const asYamlList = (items: string[]): string =>
  items.map((item) => `- ${item}`).join("\n");

const INLINE_MD_PATTERN = /`([^`]+)`|\*\*([\s\S]+?)\*\*/g;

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
        themes: {
          dark: "github-dark-default",
          light: "github-light",
        },
        defaultColor: false,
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
          {copied() ? (
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" width="14" height="14">
              <path stroke-linecap="round" stroke-linejoin="round" d="m4.5 12.75 6 6 9-13.5" />
            </svg>
          ) : (
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.5" stroke="currentColor" width="14" height="14">
              <path stroke-linecap="round" stroke-linejoin="round" d="M15.666 3.888A2.25 2.25 0 0 0 13.5 2.25h-3c-1.03 0-1.9.693-2.166 1.638m7.332 0c.055.194.084.4.084.612v0a.75.75 0 0 1-.75.75H9a.75.75 0 0 1-.75-.75v0c0-.212.03-.418.084-.612m7.332 0c.646.049 1.288.11 1.927.184 1.1.128 1.907 1.077 1.907 2.185V19.5a2.25 2.25 0 0 1-2.25 2.25H6.75A2.25 2.25 0 0 1 4.5 19.5V6.257c0-1.108.806-2.057 1.907-2.185a48.208 48.208 0 0 1 1.927-.184" />
            </svg>
          )}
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

export const QuadrantGroupHeader = (props: { quadrant: QuadrantId }) => (
  <li class="mcp-quadrant-group-header ink-rule ink-rule--fine" aria-hidden="true">
    {QUADRANT_META[props.quadrant].label}
  </li>
);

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
          <button
            class="mcp-prev-next-btn"
            onClick={() => props.onNavigate(prev().id)}
          >
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" width="14" height="14">
              <path stroke-linecap="round" stroke-linejoin="round" d="M15.75 19.5 8.25 12l7.5-7.5" />
            </svg>
            <span class="mcp-prev-next-label">{prev().label}</span>
          </button>
        )}
      </Show>
      <Show when={props.nextSection}>
        {(next) => (
          <button
            class="mcp-prev-next-btn"
            onClick={() => props.onNavigate(next().id)}
          >
            <span class="mcp-prev-next-label">{next().label}</span>
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" width="14" height="14">
              <path stroke-linecap="round" stroke-linejoin="round" d="m8.25 4.5 7.5 7.5-7.5 7.5" />
            </svg>
          </button>
        )}
      </Show>
    </nav>
  </div>
);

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
