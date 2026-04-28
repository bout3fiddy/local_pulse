/**
 * CLI documentation body rendered inside the `/dev` page main column.
 * Consumer: `../DevDocs.tsx`.
 *
 * Sections are organized under Divio's four documentation quadrants:
 * Tutorial (agent-driven + manual), How-to (task recipes), Reference
 * (auto-rendered from `@localpulse/cli/docs`), Explanation (the "why").
 *
 * Section gating: only the currently active section mounts so shiki does
 * not re-highlight unrelated snippets when the user jumps between nav items.
 */

import { For, Show, type Accessor } from "solid-js";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/design-system/primitives/Table";
import {
  AUDIT_CHECKS,
  AUDIT_DESCRIPTION,
  AUDIT_EXAMPLE,
  AUDIT_JSON_NOTE,
  AUDIT_RULES,
  CLI_AGENT_TUTORIAL_AUTH_NOTE,
  CLI_AGENT_TUTORIAL_PROMPT,
  CLI_AGENT_TUTORIAL_STEPS,
  CLI_EDIT_EVENT_FIELDS,
  CLI_EXIT_CODES,
  CLI_EXPLAIN_AUDIT_MODES,
  CLI_EXPLAIN_AUTH_NON_BLOCKING,
  CLI_EXPLAIN_DRAFTS_VS_PUBLISHED,
  CLI_EXPLAIN_SELF_DESCRIBING,
  CLI_EXPLAIN_TOKEN_MODEL,
  CLI_HOWTO_RECIPES,
  CLI_MANUAL_TUTORIAL_STEPS,
  CLI_VERSION,
  ENV_VARS,
  EVENT_INPUT_JSON_SCHEMA_PRETTY,
  EXIT_CODES,
  GLOBAL_FLAGS,
  SCHEMA_SECTIONS,
} from "@/content/devdocs/cliContent";
import type { NavItem, NavSectionId } from "@/content/devdocs/types";
import {
  AgentStep,
  CodeSnippet,
  HowToSection,
  inlineCodeFromTicks,
  SectionTitleRow,
  TutorialStep,
} from "../DevDocsPrimitives";
import {
  isReferenceCommandSection,
  ReferenceCommandsSection,
} from "./ReferenceCommandsSection";

type CliDocSectionsProps = {
  activeSection: Accessor<NavSectionId>;
  setActiveSection: (id: NavSectionId) => void;
  prevSection: Accessor<NavItem | null>;
  nextSection: Accessor<NavItem | null>;
  runWithoutScrollJump: (action: () => void) => void;
};

export const CliDocSections = (props: CliDocSectionsProps) => (
  <>
    {/* ========================================================= Tutorial */}
    <Show when={props.activeSection() === "cli-tutorial-install"}>
      <section id="cli-tutorial-install">
        <SectionTitleRow
          title="Install"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-5">
          <p class="mcp-body cli-version-line text-muted-foreground">
            You're reading docs for <strong>CLI v{CLI_VERSION}</strong>. Run{" "}
            <code>localpulse --version</code> to confirm your install matches.
          </p>
          <p class="mcp-body">
            The <code>localpulse</code> CLI is a single ESM package published
            to npm as <code>@localpulse/cli</code>. Pick the shortest path
            that fits your environment.
          </p>

          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Zero-install — recommended for one-shot runs</h3>
            <p class="mcp-body text-muted-foreground">
              <code>bunx</code> downloads and runs the published tarball per
              invocation. No global state, no shell config, no symlink to
              manage. Ideal for CI jobs and agent environments.
            </p>
            <CodeSnippet
              code={`bunx @localpulse/cli --help
bunx @localpulse/cli search "amsterdam"`}
              label="bunx usage"
              lang="bash"
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
          </div>

          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Global install</h3>
            <p class="mcp-body text-muted-foreground">
              If you'll run <code>localpulse</code> regularly, install once
              and get a bare <code>localpulse</code> binary on your{" "}
              <code>PATH</code>.
            </p>
            <CodeSnippet
              code={`bun add -g @localpulse/cli
localpulse --version   # prints ${CLI_VERSION}`}
              label="global install"
              lang="bash"
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
          </div>

          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Working from the repo (contributors)</h3>
            <p class="mcp-body text-muted-foreground">
              Clone the repo and link the local workspace into Bun's global
              bin — edits under <code>packages/lp-cli/src/</code> take effect
              immediately.
            </p>
            <CodeSnippet
              code={`git clone <repo> && cd local_pulse
bun install
cd packages/lp-cli && bun link
localpulse --help`}
              label="repo setup"
              lang="bash"
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
            <p class="mcp-body text-muted-foreground text-sm">
              <strong>Gotcha:</strong> if{" "}
              <code>~/.bun/bin/localpulse</code> resolves to the npm
              tarball (e.g. from a stray{" "}
              <code>bun install -g @localpulse/cli</code>), repo-side
              commands silently go missing. Fix with a fresh{" "}
              <code>bun link</code> from <code>packages/lp-cli</code>.
            </p>
          </div>

          <p class="mcp-body text-muted-foreground">
            Next: confirm your install works by running a search — see{" "}
            <button
              type="button"
              class="mcp-inline-link"
              onClick={() => props.setActiveSection("cli-howto-search")}
            >
              How to search events from the terminal
            </button>
            . Search is public and needs no token.
          </p>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-tutorial-agent"}>
      <section id="cli-tutorial-agent">
        <SectionTitleRow
          title="Have an agent publish for you"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-5">
          <p class="mcp-body">
            The <code>localpulse</code> CLI is a self-describing teaching
            surface. An agent can start from a one-line instruction and
            discover the entire workflow by running the CLI itself. No prompt
            engineering, no pre-loaded reference.
          </p>

          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">The prompt</h3>
            <p class="mcp-body text-muted-foreground">
              Paste this (or something like it) into your agent. That's the
              whole instruction.
            </p>
            <CodeSnippet
              code={CLI_AGENT_TUTORIAL_PROMPT}
              label="Agent prompt"
              lang="text"
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
          </div>

          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">What the agent does, annotated</h3>
            <p class="mcp-body text-muted-foreground">
              Each step the agent runs is self-discovered from the previous
              command's output. Nothing is pre-prompted beyond the line above.
            </p>
            <ol class="mcp-agent-step-list">
              <For each={CLI_AGENT_TUTORIAL_STEPS}>
                {(step, index) => (
                  <AgentStep
                    index={index() + 1}
                    command={step.command}
                    outcome={step.outcome}
                    why={step.why}
                    runWithoutScrollJump={props.runWithoutScrollJump}
                  />
                )}
              </For>
            </ol>
          </div>

          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">How the agent gets paired</h3>
            <p class="mcp-body">
              {inlineCodeFromTicks(CLI_AGENT_TUTORIAL_AUTH_NOTE.intro)}
            </p>
            <ol class="list-decimal space-y-2 pl-5 mcp-body">
              <For each={CLI_AGENT_TUTORIAL_AUTH_NOTE.paths}>
                {(path) => <li>{inlineCodeFromTicks(path)}</li>}
              </For>
            </ol>
            <p class="mcp-body">
              {inlineCodeFromTicks(CLI_AGENT_TUTORIAL_AUTH_NOTE.outro)}
            </p>
          </div>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-tutorial-manual"}>
      <section id="cli-tutorial-manual">
        <SectionTitleRow
          title="Publish manually"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <p class="mcp-body cli-version-line text-muted-foreground">
            You're reading docs for <strong>CLI v{CLI_VERSION}</strong>. Run{" "}
            <code>localpulse --version</code> to check your install.
          </p>
          <p class="mcp-body">
            End-to-end walk-through from install to live event. For an
            agent-driven version of the same flow, see "Have an agent publish
            for you" above.
          </p>
          <ol class="mcp-tutorial-list">
            <For each={CLI_MANUAL_TUTORIAL_STEPS}>
              {(step, index) => (
                <TutorialStep index={index() + 1} title={step.title}>
                  <p class="mcp-body">{inlineCodeFromTicks(step.body)}</p>
                  <Show when={step.code}>
                    {(code) => (
                      <CodeSnippet
                        code={code()}
                        label={step.title}
                        lang={
                          step.code!.trim().startsWith("{") ? "json" : "bash"
                        }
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
    <For each={CLI_HOWTO_RECIPES}>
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
    <Show when={isReferenceCommandSection(props.activeSection())}>
      <ReferenceCommandsSection
        activeSection={props.activeSection}
        setActiveSection={props.setActiveSection}
        prevSection={props.prevSection}
        nextSection={props.nextSection}
        runWithoutScrollJump={props.runWithoutScrollJump}
      />
    </Show>

    <Show when={props.activeSection() === "cli-ref-global-flags"}>
      <section id="cli-ref-global-flags">
        <SectionTitleRow
          title="Global flags"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <p class="mcp-body text-muted-foreground">
            Accepted by every subcommand.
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
                <For each={GLOBAL_FLAGS}>
                  {(f) => (
                    <TableRow>
                      <TableCell class="font-mono text-xs">
                        {f.name}
                        {f.value ? ` ${f.value}` : ""}
                      </TableCell>
                      <TableCell class="text-muted-foreground">
                        {f.description}
                      </TableCell>
                    </TableRow>
                  )}
                </For>
              </TableBody>
            </Table>
          </div>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-ref-exit-codes"}>
      <section id="cli-ref-exit-codes">
        <SectionTitleRow
          title="Exit codes"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <div class="mcp-table-wrap">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Code</TableHead>
                  <TableHead>Meaning</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <For each={EXIT_CODES}>
                  {(row) => (
                    <TableRow>
                      <TableCell class="font-mono text-xs">{row.code}</TableCell>
                      <TableCell class="text-muted-foreground">
                        {row.meaning}
                      </TableCell>
                    </TableRow>
                  )}
                </For>
              </TableBody>
            </Table>
          </div>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-ref-env-vars"}>
      <section id="cli-ref-env-vars">
        <SectionTitleRow
          title="Environment variables"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <div class="mcp-table-wrap">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Variable</TableHead>
                  <TableHead>Purpose</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <For each={ENV_VARS}>
                  {(row) => (
                    <TableRow>
                      <TableCell class="font-mono text-xs">{row.name}</TableCell>
                      <TableCell class="text-muted-foreground">
                        {row.description}
                      </TableCell>
                    </TableRow>
                  )}
                </For>
              </TableBody>
            </Table>
          </div>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-ref-schema"}>
      <section id="cli-ref-schema">
        <SectionTitleRow
          title="Event schema"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <p class="mcp-body text-muted-foreground">
            {inlineCodeFromTicks(
              "The `event.json` payload matches the `EventInput` schema. Whatever you put in the JSON is what shows up on the event page. Run `localpulse drafts schema` to fetch this contract from the CLI; pass `--field <path>` for a single fragment (e.g. `entities[].links[].type`).",
            )}
          </p>
          <div class="mcp-stack" style="gap: 16px;">
            <For each={SCHEMA_SECTIONS}>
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
          <div class="mcp-stack" style="gap: 8px;">
            <h3 class="mcp-subsection-title">Full JSON Schema</h3>
            <p class="mcp-body text-muted-foreground text-sm">
              Identical to the bytes <code>localpulse drafts schema</code> prints — derived from the same Zod source as the backend's <code>/.well-known/localpulse/event-schema.json</code> route.
            </p>
            <CodeSnippet
              code={EVENT_INPUT_JSON_SCHEMA_PRETTY}
              label="Event input — JSON Schema"
              lang="json"
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
          </div>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-ref-editable"}>
      <section id="cli-ref-editable">
        <SectionTitleRow
          title="Editable fields"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <p class="mcp-body text-muted-foreground">
            Fields accepted by <code>localpulse events edit &lt;poster_id&gt; --set</code>{" "}
            (published events). Draft-side fields follow the same schema —
            see the Event schema section above.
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
                      <TableCell class="text-muted-foreground">
                        {row.constraint}
                      </TableCell>
                    </TableRow>
                  )}
                </For>
              </TableBody>
            </Table>
          </div>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-ref-audit"}>
      <section id="cli-ref-audit">
        <SectionTitleRow
          title="Audit checks"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <p class="mcp-body">{AUDIT_DESCRIPTION}</p>
          <div class="mcp-table-wrap">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Section</TableHead>
                  <TableHead>Required fields</TableHead>
                  <TableHead>Checks</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <For each={AUDIT_CHECKS}>
                  {(row) => (
                    <TableRow>
                      <TableCell>{row.section}</TableCell>
                      <TableCell class="text-muted-foreground">
                        {inlineCodeFromTicks(row.required)}
                      </TableCell>
                      <TableCell class="text-muted-foreground">
                        {inlineCodeFromTicks(row.checks)}
                      </TableCell>
                    </TableRow>
                  )}
                </For>
              </TableBody>
            </Table>
          </div>
          <div class="mcp-stack" style="gap: 8px;">
            <h3 class="mcp-subsection-title">Audit-rule registry</h3>
            <p class="mcp-body text-muted-foreground text-sm">
              Every audit finding the runtime emits ties back to a stable
              <code> rule_id</code> in this registry. The CLI ships
              <code> inline_rule</code> and <code>charter_anchor</code>
              alongside each emitted finding so the violated rule is
              self-teaching at the failure site — the anchor links into
              the Charter tab.
            </p>
            <div class="mcp-table-wrap">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Rule ID</TableHead>
                    <TableHead>Charter</TableHead>
                    <TableHead>Severity</TableHead>
                    <TableHead>Inline rule</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <For each={AUDIT_RULES}>
                    {(rule) => (
                      <TableRow>
                        <TableCell class="font-mono text-xs">{rule.id}</TableCell>
                        <TableCell class="font-mono text-xs">{rule.charter_anchor}</TableCell>
                        <TableCell class="text-muted-foreground">{rule.severity}</TableCell>
                        <TableCell class="text-muted-foreground">
                          {inlineCodeFromTicks(rule.inline_rule)}
                        </TableCell>
                      </TableRow>
                    )}
                  </For>
                </TableBody>
              </Table>
            </div>
          </div>
          <div class="mcp-stack" style="gap: 8px;">
            <h3 class="mcp-subsection-title">Example finding</h3>
            <CodeSnippet
              code={AUDIT_EXAMPLE}
              label="Audit finding example"
              lang="text"
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
          </div>
          <p class="mcp-body text-muted-foreground text-sm">
            {AUDIT_JSON_NOTE}
          </p>
        </div>
      </section>
    </Show>

    {/* ======================================================= Explanation */}
    <Show when={props.activeSection() === "cli-explain-self-describing"}>
      <section id="cli-explain-self-describing">
        <SectionTitleRow
          title="Self-describing CLI for agents"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface mcp-prose space-y-4">
          <For each={CLI_EXPLAIN_SELF_DESCRIBING}>
            {(paragraph) => (
              <p class="mcp-body">{inlineCodeFromTicks(paragraph)}</p>
            )}
          </For>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-explain-drafts-vs-published"}>
      <section id="cli-explain-drafts-vs-published">
        <SectionTitleRow
          title="Drafts vs published events"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface mcp-prose space-y-4">
          <For each={CLI_EXPLAIN_DRAFTS_VS_PUBLISHED}>
            {(paragraph) => (
              <p class="mcp-body">{inlineCodeFromTicks(paragraph)}</p>
            )}
          </For>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-explain-audit-modes"}>
      <section id="cli-explain-audit-modes">
        <SectionTitleRow
          title="Audit modes: blocks vs warns"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface mcp-prose space-y-4">
          <p class="mcp-body">
            {inlineCodeFromTicks(CLI_EXPLAIN_AUDIT_MODES.intro)}
          </p>
          <ul class="list-disc space-y-2 pl-5 mcp-body">
            <For each={CLI_EXPLAIN_AUDIT_MODES.modes}>
              {(mode) => <li>{inlineCodeFromTicks(mode)}</li>}
            </For>
          </ul>
          <p class="mcp-body">
            {inlineCodeFromTicks(CLI_EXPLAIN_AUDIT_MODES.outro)}
          </p>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-explain-token"}>
      <section id="cli-explain-token">
        <SectionTitleRow
          title="Token model"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface mcp-prose space-y-4">
          <For each={CLI_EXPLAIN_TOKEN_MODEL}>
            {(paragraph) => (
              <p class="mcp-body">{inlineCodeFromTicks(paragraph)}</p>
            )}
          </For>
        </div>
      </section>
    </Show>

    <Show when={props.activeSection() === "cli-explain-auth-non-blocking"}>
      <section id="cli-explain-auth-non-blocking">
        <SectionTitleRow
          title="Why auth is non-blocking"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface mcp-prose space-y-4">
          <For each={CLI_EXPLAIN_AUTH_NON_BLOCKING}>
            {(paragraph) => (
              <p class="mcp-body">{inlineCodeFromTicks(paragraph)}</p>
            )}
          </For>
        </div>
      </section>
    </Show>
  </>
);
