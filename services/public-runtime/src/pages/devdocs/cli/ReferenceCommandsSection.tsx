/**
 * Reference → All commands sub-page. Owns:
 * - The parent overview page (`cli-ref-commands`) — lists every command as a
 *   clickable pill, plus a compact table users can scan.
 * - Per-command sub-pages (`cli-ref-commands:<cmd.id>`) — one full
 *   `CommandCard` render per command, deep-linkable.
 *
 * The pill strip stays mounted across sub-pages so the user has a permanent
 * navigator. Only one command body mounts at a time (matches the single-mount
 * gating used by the rest of the CLI doc sections so shiki does not
 * re-highlight unrelated snippets).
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
  REFERENCE_COMMAND_SUB_ITEMS,
  type Command,
} from "@/content/devdocs/cliContent";
import { CLI_REF_COMMAND_PREFIX, type NavItem, type NavSectionId } from "@/content/devdocs/types";
import {
  CodeSnippet,
  ResponseBlock,
  SectionTitleRow,
} from "../DevDocsPrimitives";

const OVERVIEW_PILL: NavItem = {
  id: "cli-ref-commands",
  label: "Overview",
  quadrant: "reference",
};

const PILL_ITEMS: NavItem[] = [OVERVIEW_PILL, ...REFERENCE_COMMAND_SUB_ITEMS];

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
  const activeCommandId = createMemo(() => refCommandIdFromSection(props.activeSection()));
  const activeCommand = createMemo<Command | null>(() => {
    const id = activeCommandId();
    if (!id) return null;
    return COMMANDS_WITHOUT_ROOT.find((c) => c.id === id) ?? null;
  });

  const onNavigate = (id: NavSectionId) => {
    if (id === props.activeSection()) return;
    props.runWithoutScrollJump(() => props.setActiveSection(id));
  };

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
            title={`${cmd().label} · localpulse ${cmd().id.replace(/\./g, " ")}`}
            prevSection={props.prevSection()}
            nextSection={props.nextSection()}
            onNavigate={props.setActiveSection}
          />
        )}
      </Show>

      <div class="mcp-section-surface space-y-4">
        <nav class="cli-ref-command-pills" aria-label="Commands">
          <For each={PILL_ITEMS}>
            {(item) => (
              <button
                type="button"
                class="cli-ref-command-pill"
                data-active={props.activeSection() === item.id}
                onClick={() => onNavigate(item.id)}
              >
                {item.label}
              </button>
            )}
          </For>
        </nav>

        <Show
          when={activeCommand()}
          fallback={
            <CommandOverview
              onSelect={onNavigate}
            />
          }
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
 * Compact index of every command rendered on the parent page. Click a row to
 * open its sub-page — same target as clicking the pill.
 */
const CommandOverview = (props: { onSelect: (id: NavSectionId) => void }) => (
  <div class="mcp-stack" style="gap: 12px;">
    <p class="mcp-body text-muted-foreground">
      Pick a command to see its usage, flags, examples, and a sample of its
      output. Each command is deep-linkable: the Overview lives at{" "}
      <code>/dev#cli-ref-commands</code> and each sub-page at{" "}
      <code>/dev#cli-ref-commands:&lt;command-id&gt;</code>.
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
            {(cmd) => (
              <TableRow>
                <TableCell class="font-mono text-xs">
                  <button
                    type="button"
                    class="cli-ref-command-overview-link"
                    onClick={() => props.onSelect(refCommandSectionId(cmd.id))}
                  >
                    {cmd.usage.replace(/^localpulse\s+/, "")}
                  </button>
                </TableCell>
                <TableCell class="text-muted-foreground">{cmd.summary}</TableCell>
              </TableRow>
            )}
          </For>
        </TableBody>
      </Table>
    </div>
  </div>
);

/**
 * Per-command render. Extracted from the legacy inline list in CliDocSections
 * so the single-mount semantic (only one CodeSnippet at a time) survives the
 * move to sub-pagination.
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
