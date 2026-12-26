/**
 * Reference → All commands and its per-command sub-pages.
 *
 * The sidebar owns navigation — each command appears as a nested entry under
 * "All commands", grouped by parent (auth / drafts / config). This component
 * just renders the right body for the active section:
 * - `cli-ref-commands` → the overview table (click-through index).
 * - `cli-ref-commands:<cmd.id>` → one full `CommandCard` for that command.
 *
 * Single-mount semantic preserved: only one `<Show>` branch fires at a time
 * so shiki does not re-highlight unrelated snippets on navigation.
 */

import { createMemo, For, Show, type Accessor } from "solid-js";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/design-system/primitives/Table";
import {
  CLI_COMMAND_SAMPLE_OUTPUTS,
  COMMANDS,
  formatExamplesWithLabels,
  refCommandIdFromSection,
  refCommandSectionId,
  type Command,
} from "@/content/devdocs/cliContent";
import { CLI_REF_COMMAND_PREFIX, type NavItem, type NavSectionId } from "@/content/devdocs/types";
import {
  CodeSnippet,
  inlineCodeFromTicks,
  ResponseBlock,
  SectionTitleRow,
} from "../DevDocsPrimitives";

type Props = {
  activeSection: Accessor<NavSectionId>;
  setActiveSection: (id: NavSectionId) => void;
  prevSection: Accessor<NavItem | null>;
  nextSection: Accessor<NavItem | null>;
  runWithoutScrollJump: (action: () => void) => void;
};

const COMMANDS_WITHOUT_ROOT = COMMANDS.filter((c) => c.id !== "root");

export const isReferenceCommandSection = (id: NavSectionId): boolean =>
  id === "cli-ref-commands" || id.startsWith(CLI_REF_COMMAND_PREFIX);

export const ReferenceCommandsSection = (props: Props) => {
  const activeCommand = createMemo<Command | null>(() => {
    const id = refCommandIdFromSection(props.activeSection());
    if (!id) return null;
    return COMMANDS_WITHOUT_ROOT.find((c) => c.id === id) ?? null;
  });

  return (
    <section id="cli-ref-commands">
      <Show
        when={activeCommand()}
        fallback={
          <SectionTitleRow
            title="All commands"
            prevSection={props.prevSection()}
            nextSection={props.nextSection()}
            onNavigate={props.setActiveSection}
          />
        }
      >
        {(cmd) => (
          <SectionTitleRow
            title={`localpulse ${cmd().id.replace(/\./g, " ")}`}
            prevSection={props.prevSection()}
            nextSection={props.nextSection()}
            onNavigate={props.setActiveSection}
          />
        )}
      </Show>

      <div class="mcp-section-surface space-y-4">
        <Show
          when={activeCommand()}
          fallback={<CommandOverview onSelect={props.setActiveSection} />}
        >
          {(cmd) => (
            <CommandCard
              cmd={cmd()}
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
          )}
        </Show>
      </div>
    </section>
  );
};

/**
 * Compact index rendered on the `cli-ref-commands` parent page — scanning
 * list of every command with its summary. Click a row to jump to that
 * command's sub-page (same target as the sidebar nested link).
 */
const CommandOverview = (props: { onSelect: (id: NavSectionId) => void }) => (
  <div class="mcp-stack" style="gap: 12px;">
    <p class="mcp-body text-muted-foreground">
      Pick a command from the sidebar or the list below to see its usage,
      flags, examples, and a sample of its output. Each command is
      deep-linkable at <code>/dev#cli-ref-commands:&lt;command-id&gt;</code>.
    </p>
    <div class="mcp-table-wrap">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Command</TableHead>
            <TableHead>Summary</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <For each={COMMANDS_WITHOUT_ROOT}>
            {(cmd) => {
              const sectionId = refCommandSectionId(cmd.id);
              return (
                <TableRow>
                  <TableCell class="font-mono text-xs">
                    <a
                      href={`#${sectionId}`}
                      class="cli-ref-command-overview-link"
                      onClick={() => props.onSelect(sectionId)}
                    >
                      {cmd.usage.replace(/^localpulse\s+/, "")}
                    </a>
                  </TableCell>
                  <TableCell class="text-muted-foreground">{cmd.summary}</TableCell>
                </TableRow>
              );
            }}
          </For>
        </TableBody>
      </Table>
    </div>
  </div>
);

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
                    {inlineCodeFromTicks(f.description)}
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
        code={formatExamplesWithLabels(props.cmd.examples)}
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
