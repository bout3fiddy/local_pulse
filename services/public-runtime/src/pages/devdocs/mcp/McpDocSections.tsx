/**
 * MCP documentation body rendered inside the `/dev` page main column.
 * Consumers: `../DevDocs.tsx` (renders this when the MCP tab is active).
 *
 * Sections are organized under Divio's four documentation quadrants:
 * Tutorial, How-to, Reference, Explanation. Section gating: only the
 * currently active section mounts so shiki does not re-highlight unrelated
 * snippets when the user jumps between nav items.
 */

import { For, Show, type Accessor } from "solid-js";
import {
  ERROR_POINTS,
  EXPLAIN_CLIENTS,
  EXPLAIN_READONLY_BODY,
  EXPLAIN_SCOPE_BODY,
  HOWTO_RECIPES,
  LIMIT_ROWS,
  STARTUP_CHECKLIST_POINTS,
  TOOL_DOCS,
  TRANSPORT_FACTS,
  TUTORIAL_FIRST_SEARCH_STEPS,
} from "@/content/devdocs/mcpContent";
import type { NavItem, NavSectionId } from "@/content/devdocs/types";
import {
  asYamlList,
  CodeSnippet,
  HowToSection,
  inlineCodeFromTicks,
  ResponseBlock,
  SectionTitleRow,
  TutorialStep,
} from "../DevDocsPrimitives";
import type { McpDeploymentInfo } from "./mcpDeploymentTypes";

type McpDocSectionsProps = {
  activeSection: Accessor<NavSectionId>;
  setActiveSection: (id: NavSectionId) => void;
  prevSection: Accessor<NavItem | null>;
  nextSection: Accessor<NavItem | null>;
  deployment: Accessor<McpDeploymentInfo>;
  serverUrl: Accessor<string>;
  envExample: Accessor<string>;
  runWithoutScrollJump: (action: () => void) => void;
};

export const McpDocSections = (props: McpDocSectionsProps) => (
  <>
    {/* ========================================================= Tutorial */}
    <Show when={props.activeSection() === "mcp-tutorial-first-search"}>
      <section id="mcp-tutorial-first-search">
        <SectionTitleRow
          title="Your first MCP search"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <p class="mcp-body">
          A short, linear walk-through from zero config to a working search.
          No auth, no curl — any MCP-capable client works.
        </p>
        <div class="mcp-section-surface space-y-4">
          <ol class="mcp-tutorial-list">
            <For each={TUTORIAL_FIRST_SEARCH_STEPS}>
              {(step, index) => (
                <TutorialStep index={index() + 1} title={step.title}>
                  <p class="mcp-body">{inlineCodeFromTicks(step.body)}</p>
                  <Show when={step.code}>
                    {(code) => (
                      <CodeSnippet
                        code={code()}
                        label={step.title}
                        lang={step.code!.trim().startsWith("{") ? "json" : "bash"}
                        runWithoutScrollJump={props.runWithoutScrollJump}
                      />
                    )}
                  </Show>
                  <Show when={step.verify}>
                    {(verify) => (
                      <p class="mcp-body text-muted-foreground text-sm">
                        <strong>Verify:</strong> {inlineCodeFromTicks(verify())}
                      </p>
                    )}
                  </Show>
                </TutorialStep>
              )}
            </For>
          </ol>
        </div>
      </section>
    </Show>

    {/* ========================================================= How-to */}
    <For each={HOWTO_RECIPES}>
      {(recipe) => (
        <HowToSection
          recipe={recipe}
          activeSection={props.activeSection}
          prevSection={props.prevSection}
          nextSection={props.nextSection}
          setActiveSection={props.setActiveSection}
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
      )}
    </For>

    {/* ========================================================= Reference */}
    <Show when={props.activeSection() === "mcp-ref-transport"}>
      <section id="mcp-ref-transport">
        <SectionTitleRow
          title="Transport & endpoint"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
            <For each={TRANSPORT_FACTS}>
              {(point) => <li>{inlineCodeFromTicks(point)}</li>}
            </For>
          </ul>
          <p class="mcp-body text-muted-foreground text-sm">
            Current endpoint for this page: <code>{props.serverUrl()}</code>.
          </p>
          <CodeSnippet
            code={props.envExample()}
            label="Environment variables"
            lang="bash"
            runWithoutScrollJump={props.runWithoutScrollJump}
          />
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "mcp-ref-tools"}>
      <section id="mcp-ref-tools">
        <SectionTitleRow
          title="Tools"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <p class="mcp-body">Complete MCP v1 tool catalog.</p>
        <div class="mcp-stack" style="gap: 24px;">
          <For each={TOOL_DOCS}>
            {(tool) => (
              <div class="mcp-reference-card mcp-stack" style="gap: 10px;">
                <div class="mcp-reference-card-header">
                  <code class="mcp-reference-card-name">{tool.name}</code>
                  <p class="mcp-reference-card-description mcp-body">
                    {inlineCodeFromTicks(tool.purpose)}
                  </p>
                </div>
                <CodeSnippet
                  code={asYamlList([
                    ...tool.arguments,
                    "",
                    ...tool.notes.map((n) => `# ${n}`),
                  ])}
                  label={tool.name}
                  lang="yaml"
                  class="mcp-tool-detail-block"
                  copyable={false}
                  runWithoutScrollJump={props.runWithoutScrollJump}
                />
                <ResponseBlock
                  code={tool.sampleResponse}
                  label={`${tool.name} response`}
                  lang="json"
                  runWithoutScrollJump={props.runWithoutScrollJump}
                />
              </div>
            )}
          </For>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "mcp-ref-limits"}>
      <section id="mcp-ref-limits">
        <SectionTitleRow
          title="Limits"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
            <For each={LIMIT_ROWS}>
              {(row) => (
                <li>
                  <code>{row.parameter}</code> — <strong>{row.bound}</strong>.{" "}
                  {row.notes}
                </li>
              )}
            </For>
          </ul>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "mcp-ref-errors"}>
      <section id="mcp-ref-errors">
        <SectionTitleRow
          title="Error codes"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
            <For each={ERROR_POINTS}>
              {(point) => <li>{inlineCodeFromTicks(point)}</li>}
            </For>
          </ul>
          <h3 class="mcp-subsection-title">Common startup issues</h3>
          <ul class="list-disc space-y-2 pl-5 mcp-body text-muted-foreground">
            <For each={STARTUP_CHECKLIST_POINTS}>
              {(point) => <li>{inlineCodeFromTicks(point)}</li>}
            </For>
          </ul>
        </div>
      </section>
    </Show>

    {/* ======================================================= Explanation */}
    <Show when={props.activeSection() === "mcp-explain-readonly"}>
      <section id="mcp-explain-readonly">
        <SectionTitleRow
          title="Why MCP is read-only"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface mcp-prose space-y-4">
          <For each={EXPLAIN_READONLY_BODY}>
            {(paragraph) => (
              <p class="mcp-body">{inlineCodeFromTicks(paragraph)}</p>
            )}
          </For>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "mcp-explain-clients"}>
      <section id="mcp-explain-clients">
        <SectionTitleRow
          title="Clients & config drop-ins"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-5">
          <p class="mcp-body">
            Three config snippets for common MCP clients. No tokens — read
            access is public.
          </p>
          <For each={EXPLAIN_CLIENTS}>
            {(client) => (
              <div class="mcp-stack" style="gap: 8px;">
                <h3 class="mcp-subsection-title">{client.name}</h3>
                <CodeSnippet
                  code={client.code}
                  label={`${client.name} config`}
                  lang={client.format === "json" ? "json" : "text"}
                  runWithoutScrollJump={props.runWithoutScrollJump}
                />
                <Show when={client.notes}>
                  {(notes) => (
                    <p class="mcp-body text-muted-foreground text-sm">
                      {inlineCodeFromTicks(notes())}
                    </p>
                  )}
                </Show>
              </div>
            )}
          </For>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "mcp-explain-scope"}>
      <section id="mcp-explain-scope">
        <SectionTitleRow
          title="Data scope & freshness"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface mcp-prose space-y-4">
          <For each={EXPLAIN_SCOPE_BODY}>
            {(paragraph) => (
              <p class="mcp-body">{inlineCodeFromTicks(paragraph)}</p>
            )}
          </For>
        </div>
      </section>
    </Show>
  </>
);
