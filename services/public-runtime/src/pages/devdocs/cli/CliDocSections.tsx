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
  CLI_AGENT_TUTORIAL_AUTH_NOTE,
  CLI_AGENT_TUTORIAL_PROMPT,
  CLI_AGENT_TUTORIAL_STEPS,
  CLI_COMMAND_SAMPLE_OUTPUTS,
  CLI_EDIT_EVENT_FIELDS,
  CLI_EXIT_CODES,
  CLI_EXPLAIN_AUDIT_MODES,
  CLI_EXPLAIN_DRAFTS_VS_PUBLISHED,
  CLI_EXPLAIN_SELF_DESCRIBING,
  CLI_EXPLAIN_TOKEN_MODEL,
  CLI_HOWTO_RECIPES,
  CLI_MANUAL_TUTORIAL_STEPS,
  CLI_VERSION,
  COMMANDS,
  ENV_VARS,
  EXIT_CODES,
  GLOBAL_FLAGS,
  SCHEMA_SECTIONS,
  type Command,
} from "@/content/devdocs/cliContent";
import type { NavItem, NavSectionId } from "@/content/devdocs/types";
import {
  AgentStep,
  CodeSnippet,
  HowToSection,
  inlineCodeFromTicks,
  ResponseBlock,
  SectionTitleRow,
  TutorialStep,
} from "../DevDocsPrimitives";

type CliDocSectionsProps = {
  activeSection: Accessor<NavSectionId>;
  setActiveSection: (id: NavSectionId) => void;
  prevSection: Accessor<NavItem | null>;
  nextSection: Accessor<NavItem | null>;
  runWithoutScrollJump: (action: () => void) => void;
};

/**
 * Inline reference card for a single `Command` entry, used by the Reference
 * "All commands" section. Renders summary, usage, flags table, examples.
 */
const CommandCard = (props: {
  cmd: Command;
  runWithoutScrollJump: (action: () => void) => void;
}) => (
  <div class="mcp-reference-card mcp-stack" style="gap: 10px;">
    <div class="mcp-reference-card-header">
      <code class="mcp-reference-card-name">{props.cmd.usage}</code>
    </div>
    <p class="mcp-body text-muted-foreground">{props.cmd.summary}</p>
    <Show when={props.cmd.flags && props.cmd.flags.length > 0}>
      <div class="mcp-table-wrap">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Flag</TableHead>
              <TableHead>Description</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <For each={props.cmd.flags}>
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
    </Show>
    <Show when={props.cmd.examples && props.cmd.examples.length > 0}>
      <CodeSnippet
        lang="bash"
        code={(props.cmd.examples ?? [])
          .map((e) => (e.label ? `# ${e.label}\n${e.command}` : e.command))
          .join("\n\n")}
        label={`${props.cmd.label} examples`}
        runWithoutScrollJump={props.runWithoutScrollJump}
      />
    </Show>
    <Show when={CLI_COMMAND_SAMPLE_OUTPUTS[props.cmd.id]}>
      {(output) => (
        <ResponseBlock
          code={output()}
          label={`${props.cmd.label} output`}
          heading="Output"
          lang="text"
          runWithoutScrollJump={props.runWithoutScrollJump}
        />
      )}
    </Show>
  </div>
);

export const CliDocSections = (props: CliDocSectionsProps) => (
  <>
    {/* ========================================================= Tutorial */}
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
            <h3 class="mcp-subsection-title">The one thing the agent can't discover</h3>
            <p class="mcp-body">
              {inlineCodeFromTicks(CLI_AGENT_TUTORIAL_AUTH_NOTE)}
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
    <Show when={props.activeSection() === "cli-ref-commands"}>
      <section id="cli-ref-commands">
        <SectionTitleRow
          title="All commands"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <div class="mcp-stack" style="gap: 24px;">
            <For each={COMMANDS.filter((c) => c.id !== "root")}>
              {(cmd) => (
                <CommandCard
                  cmd={cmd}
                  runWithoutScrollJump={props.runWithoutScrollJump}
                />
              )}
            </For>
          </div>
        </div>
      </section>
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
              "The `event.json` payload matches the `EventDraftData` schema. Whatever you put in the JSON is what shows up on the event page.",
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
            Fields accepted by <code>localpulse edit &lt;poster_id&gt; --set</code>{" "}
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
          <For each={CLI_EXPLAIN_AUDIT_MODES}>
            {(paragraph) => (
              <p class="mcp-body">{inlineCodeFromTicks(paragraph)}</p>
            )}
          </For>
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
  </>
);
