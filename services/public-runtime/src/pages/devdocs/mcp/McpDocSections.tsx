/**
 * MCP documentation body rendered inside the `/dev` page main column.
 * Consumers: `../DevDocs.tsx` (renders this when the MCP tab is active).
 *
 * Section gating: only the currently active section mounts so shiki does
 * not re-highlight unrelated snippets when the user jumps between nav items.
 */

import {
  createMemo,
  For,
  Show,
  type Accessor,
} from "solid-js";
import {
  Callout,
  CalloutContent,
} from "@design-system/components/solidui/callout";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@design-system/components/solidui/tabs";
import {
  ERROR_POINTS,
  FAQ_ACCORDION_ITEMS,
  LIMIT_ROWS,
  OVERVIEW_USAGE_EXAMPLES,
  QUICKSTART_SNIPPETS,
  STARTUP_CHECKLIST_POINTS,
  TOOL_DOCS,
  WORKFLOW_SNIPPETS,
} from "@/content/devdocs/mcpContent";
import type { NavItem, NavSectionId, SnippetKey } from "@/content/devdocs/types";
import {
  asYamlList,
  CodeSnippet,
  inlineCodeFromTicks,
  SectionTitleRow,
} from "../DevDocsPrimitives";
import type { McpDeploymentInfo } from "./mcpDeploymentTypes";

type McpDocSectionsProps = {
  activeSection: Accessor<NavSectionId>;
  setActiveSection: (id: NavSectionId) => void;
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
