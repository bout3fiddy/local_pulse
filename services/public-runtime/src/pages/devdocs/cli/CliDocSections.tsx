import { For, Show, type Accessor, type JSXElement } from 'solid-js';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@design-system/components/solidui/table';
import {
  CLI_AUDIT_CHECKS,
  CLI_AUDIT_DESCRIPTION,
  CLI_AUDIT_EXAMPLE,
  CLI_AUDIT_JSON_NOTE,
  CLI_AUTH_POINTS,
  CLI_DRAFTS_EXAMPLE,
  CLI_DRAFTS_POINTS,
  CLI_EDIT_EVENT_FIELDS,
  CLI_EDIT_EXAMPLES,
  CLI_EDIT_POINTS,
  CLI_EVENT_JSON_SECTIONS,
  CLI_EXIT_CODES,
  CLI_INSTALL_POINTS,
  CLI_PUBLISH_EXAMPLES,
  CLI_PUBLISH_FLAGS,
  CLI_PUBLISH_MEDIA_TYPES,
  CLI_PUBLISH_MODES,
  CLI_PUBLISH_QUALITY_TIPS,
  CLI_SEARCH_EXAMPLE,
  CLI_SEARCH_POINTS,
  CLI_VERSION,
  commandById,
} from '@/content/devdocs/cliContent';
import type { Command } from '@localpulse/cli/docs';
import type { NavItem, NavSectionId } from '@/content/devdocs/types';
import {
  CodeSnippet,
  SectionTitleRow,
  inlineCodeFromTicks,
} from '../DevDocsPrimitives';

/**
 * CLI documentation body rendered inside the `/dev` page main column.
 * Covers the `localpulse` CLI sections: install, auth, publish, search,
 * drafts, edit. Consumer: `../DevDocs.tsx`.
 *
 * Section gating: only the currently active section mounts so shiki does
 * not re-highlight unrelated snippets when the user jumps between nav items.
 */

type CliDocSectionsProps = {
  activeSection: Accessor<NavSectionId>;
  setActiveSection: (id: NavSectionId) => void;
  prevSection: Accessor<NavItem | null>;
  nextSection: Accessor<NavItem | null>;
  runWithoutScrollJump: (action: () => void) => void;
};

/**
 * Generic reference section rendered from a COMMANDS entry. Used for the
 * subcommands that do not have bespoke copy blocks today — each one renders
 * the same way: summary paragraph, flags table, examples, and a collapsible
 * `localpulse <cmd> --help` snippet sourced from the CLI docs module.
 *
 * The source of truth for every piece of copy is
 * `packages/lp-cli/src/docs/commands.ts`; the CLI's own `--help` output and
 * this devdocs section render from the same Command entry.
 */
type CommandReferenceSectionProps = {
  navId: NavSectionId;
  cmd: Command;
  activeSection: Accessor<NavSectionId>;
  setActiveSection: (id: NavSectionId) => void;
  prevSection: Accessor<NavItem | null>;
  nextSection: Accessor<NavItem | null>;
  runWithoutScrollJump: (action: () => void) => void;
  extra?: () => JSXElement;
};

const CommandReferenceSection = (p: CommandReferenceSectionProps) => (
  <Show when={p.activeSection() === p.navId}>
    <section id={p.navId}>
      <SectionTitleRow
        title={p.cmd.label}
        prevSection={p.prevSection()}
        nextSection={p.nextSection()}
        onNavigate={p.setActiveSection}
      />
      <div class="mcp-section-surface space-y-4">
        <p class="mcp-body text-muted-foreground">{p.cmd.summary}</p>
        <p class="mcp-body text-muted-foreground">
          <strong>Usage:</strong> <code>{p.cmd.usage}</code>
        </p>
        <Show when={p.cmd.flags && p.cmd.flags.length > 0}>
          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Flags</h3>
            <div class="mcp-table-wrap">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Flag</TableHead>
                    <TableHead>Description</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <For each={p.cmd.flags}>
                    {(f) => (
                      <TableRow>
                        <TableCell class="font-mono text-xs">
                          {f.name}
                          {f.value ? ` ${f.value}` : ''}
                        </TableCell>
                        <TableCell class="text-muted-foreground">{f.description}</TableCell>
                      </TableRow>
                    )}
                  </For>
                </TableBody>
              </Table>
            </div>
          </div>
        </Show>
        <Show when={p.cmd.examples && p.cmd.examples.length > 0}>
          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Examples</h3>
            <CodeSnippet
              lang="bash"
              code={(p.cmd.examples ?? [])
                .map((e) => (e.label ? `# ${e.label}\n${e.command}` : e.command))
                .join('\n\n')}
              runWithoutScrollJump={p.runWithoutScrollJump}
            />
          </div>
        </Show>
        {p.extra && p.extra()}
      </div>
    </section>
  </Show>
);

export const CliDocSections = (props: CliDocSectionsProps) => (
  <>
    {/* Install */}
    <Show when={props.activeSection() === 'cli-install'}>
      <section id="cli-install">
        <SectionTitleRow
          title="Install"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <div class="cli-version-banner">
            <span class="cli-version-label">
              You're reading docs for <strong>CLI v{CLI_VERSION}</strong>
            </span>
            <span class="cli-version-hint">
              Run <code>localpulse --version</code> to check your install.
            </span>
          </div>
          <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
            <For each={CLI_INSTALL_POINTS}>
              {(point) => <li>{inlineCodeFromTicks(point)}</li>}
            </For>
          </ul>
          <CodeSnippet
            lang="bash"
            code={
              '# Zero-install (recommended)\nbunx @localpulse/cli --help\n\n# Or install globally\nbun add -g @localpulse/cli\n\n# Check installed version\nlocalpulse --version'
            }
            runWithoutScrollJump={props.runWithoutScrollJump}
          />
        </div>
      </section>
    </Show>

    {/* Authentication */}
    <Show when={props.activeSection() === 'cli-auth'}>
      <section id="cli-auth">
        <SectionTitleRow
          title="Authentication"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
            <For each={CLI_AUTH_POINTS}>
              {(point) => <li>{inlineCodeFromTicks(point)}</li>}
            </For>
          </ul>
          <CodeSnippet
            lang="bash"
            code={
              '# Login with a token\nlocalpulse auth login --token lp_cli_<uuid>_<secret>\n\n# Or login interactively\nlocalpulse auth login\n\n# Check authentication status\nlocalpulse auth status\n\n# Logout\nlocalpulse auth logout'
            }
            runWithoutScrollJump={props.runWithoutScrollJump}
          />
        </div>
      </section>
    </Show>

    {/* Publish */}
    <Show when={props.activeSection() === 'cli-publish'}>
      <section id="cli-publish">
        <SectionTitleRow
          title="Publish"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-6">
          <p class="mcp-body text-muted-foreground">
            {inlineCodeFromTicks(
              '`localpulse publish` validates, audits, and publishes an event from a JSON file and poster image. The quality audit blocks publishing if key fields are missing — use `--force` to bypass.',
            )}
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
                <For each={CLI_PUBLISH_MODES}>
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
          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Examples</h3>
            <CodeSnippet
              lang="bash"
              code={`# Publish an event\n${CLI_PUBLISH_EXAMPLES.publish}\n\n# Publish with extra media\n${CLI_PUBLISH_EXAMPLES.extras}\n\n# Bypass quality audit\n${CLI_PUBLISH_EXAMPLES.force}\n\n# Validate and audit without uploading\n${CLI_PUBLISH_EXAMPLES.dryRun}`}
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
          </div>

          {/* Event JSON schema */}
          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Event JSON Schema</h3>
            <p class="mcp-body text-muted-foreground">
              {inlineCodeFromTicks(
                'The event JSON matches the `EventDraftData` schema. Whatever you put in the JSON is what shows up on the event page.',
              )}
            </p>
            <div class="mcp-stack" style="gap: 16px;">
              <For each={CLI_EVENT_JSON_SECTIONS}>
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

          {/* Quality tips */}
          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Quality Tips</h3>
            <p class="mcp-body text-muted-foreground">
              Richer event data produces much better listings. Aim to fill as many fields as possible:
            </p>
            <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
              <For each={CLI_PUBLISH_QUALITY_TIPS}>
                {(tip) => <li>{tip}</li>}
              </For>
            </ul>
          </div>

          {/* Quality audit */}
          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Quality Audit</h3>
            <p class="mcp-body text-muted-foreground">{CLI_AUDIT_DESCRIPTION}</p>
            <div class="mcp-table-wrap">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Section</TableHead>
                    <TableHead>Required</TableHead>
                    <TableHead>Checks</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <For each={CLI_AUDIT_CHECKS}>
                    {(check) => (
                      <TableRow>
                        <TableCell class="font-mono text-xs">{check.section}</TableCell>
                        <TableCell>{inlineCodeFromTicks(check.required)}</TableCell>
                        <TableCell class="text-muted-foreground">
                          {inlineCodeFromTicks(check.checks)}
                        </TableCell>
                      </TableRow>
                    )}
                  </For>
                </TableBody>
              </Table>
            </div>
            <p class="mcp-body text-muted-foreground" style="font-size: 13px;">
              Example audit output:
            </p>
            <CodeSnippet
              lang="text"
              code={CLI_AUDIT_EXAMPLE}
              label="Audit findings example"
              copyable={false}
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
            <p class="mcp-body text-muted-foreground" style="font-size: 13px;">
              {inlineCodeFromTicks(CLI_AUDIT_JSON_NOTE)}
            </p>
          </div>

          {/* Flags & media types */}
          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Flags</h3>
            <div class="mcp-table-wrap">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Flag</TableHead>
                    <TableHead>Description</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <For each={CLI_PUBLISH_FLAGS}>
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

            {/* Supported media types */}
            <h3 class="mcp-subsection-title">Supported file types</h3>
            <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
              <For each={CLI_PUBLISH_MEDIA_TYPES}>
                {(point) => <li>{inlineCodeFromTicks(point)}</li>}
              </For>
            </ul>
          </div>
        </div>
      </section>
    </Show>

    {/* Search */}
    <Show when={props.activeSection() === 'cli-search'}>
      <section id="cli-search">
        <SectionTitleRow
          title="Search"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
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
    </Show>

    {/* Drafts */}
    <Show when={props.activeSection() === 'cli-drafts'}>
      <section id="cli-drafts">
        <SectionTitleRow
          title="Drafts"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-4">
          <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
            <For each={CLI_DRAFTS_POINTS}>
              {(point) => <li>{inlineCodeFromTicks(point)}</li>}
            </For>
          </ul>
          <CodeSnippet
            lang="bash"
            code={`# List all drafts\nlocalpulse drafts list\n\n# Filter by status\nlocalpulse drafts list --status failed\n\n# Structured JSON output with counts\n${CLI_DRAFTS_EXAMPLE}`}
            runWithoutScrollJump={props.runWithoutScrollJump}
          />

          {/* Exit codes */}
          <h3 class="mcp-subsection-title">Exit codes</h3>
          <div class="mcp-table-wrap">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Code</TableHead>
                  <TableHead>Meaning</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <For each={CLI_EXIT_CODES}>
                  {(row) => (
                    <TableRow>
                      <TableCell class="font-mono text-xs">{row.code}</TableCell>
                      <TableCell class="text-muted-foreground">{row.meaning}</TableCell>
                    </TableRow>
                  )}
                </For>
              </TableBody>
            </Table>
          </div>
        </div>
      </section>
    </Show>

    {/* Edit */}
    <Show when={props.activeSection() === 'cli-edit'}>
      <section id="cli-edit">
        <SectionTitleRow
          title="Edit"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface space-y-6">
          <p class="mcp-body text-muted-foreground">
            {inlineCodeFromTicks(
              'Edit published events via the REST API using your CLI token. First fetch the editable fields to see current values, then send a `PATCH` with only the fields you want to change.',
            )}
          </p>

          <ul class="mcp-body list-disc space-y-2 pl-5 text-muted-foreground">
            <For each={CLI_EDIT_POINTS}>
              {(point) => <li>{inlineCodeFromTicks(point)}</li>}
            </For>
          </ul>

          {/* Examples */}
          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Examples</h3>
            <CodeSnippet
              lang="bash"
              code={`# Fetch current editable fields\n${CLI_EDIT_EXAMPLES.editable}\n\n# Update event fields\n${CLI_EDIT_EXAMPLES.patchEvent}`}
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
          </div>

          {/* Event fields table */}
          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Event Fields</h3>
            <p class="mcp-body text-muted-foreground">
              {inlineCodeFromTicks(
                'Send any subset of these fields in a `PATCH /api/events/<poster_id>` request. Only provided fields are updated.',
              )}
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
                        <TableCell class="text-muted-foreground">{row.constraint}</TableCell>
                      </TableRow>
                    )}
                  </For>
                </TableBody>
              </Table>
            </div>
          </div>
        </div>
      </section>
    </Show>

    <CommandReferenceSection
      navId="cli-drafts-guide"
      cmd={commandById('drafts.guide')}
      activeSection={props.activeSection}
      setActiveSection={props.setActiveSection}
      prevSection={props.prevSection}
      nextSection={props.nextSection}
      runWithoutScrollJump={props.runWithoutScrollJump}
      extra={() => (
        <p class="mcp-body text-muted-foreground">
          The full charter renders in the <strong>Charter</strong> tab — same
          source file either way.
        </p>
      )}
    />

    <CommandReferenceSection
      navId="cli-drafts-lint"
      cmd={commandById('drafts.lint')}
      activeSection={props.activeSection}
      setActiveSection={props.setActiveSection}
      prevSection={props.prevSection}
      nextSection={props.nextSection}
      runWithoutScrollJump={props.runWithoutScrollJump}
      extra={() => (
        <p class="mcp-body text-muted-foreground">
          {inlineCodeFromTicks(
            'Runs the same structural audit as `drafts create` but offline — no network, no poster, no draft is created. Iterate on `event.json` until the audit is clean before calling `drafts create`.',
          )}
        </p>
      )}
    />

    <CommandReferenceSection
      navId="cli-drafts-delete"
      cmd={commandById('drafts.delete')}
      activeSection={props.activeSection}
      setActiveSection={props.setActiveSection}
      prevSection={props.prevSection}
      nextSection={props.nextSection}
      runWithoutScrollJump={props.runWithoutScrollJump}
    />

    <CommandReferenceSection
      navId="cli-config"
      cmd={commandById('config')}
      activeSection={props.activeSection}
      setActiveSection={props.setActiveSection}
      prevSection={props.prevSection}
      nextSection={props.nextSection}
      runWithoutScrollJump={props.runWithoutScrollJump}
      extra={() => (
        <p class="mcp-body text-muted-foreground">
          {inlineCodeFromTicks(
            'Config values are stored at `~/.config/localpulse/config.json`. The `LP_API_URL` env var overrides this; use it for one-off commands and `localpulse config set api-url` for a persistent change.',
          )}
        </p>
      )}
    />
  </>
);
