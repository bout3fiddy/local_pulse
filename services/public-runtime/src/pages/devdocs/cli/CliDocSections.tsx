/**
 * Read-only CLI documentation body rendered inside `/dev`.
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
  CLI_EXPLAIN_READONLY,
  CLI_HOWTO_RECIPES,
  CLI_VERSION,
  ENV_VARS,
  EXIT_CODES,
  GLOBAL_FLAGS,
} from "@/content/devdocs/cliContent";
import type { NavItem, NavSectionId } from "@/content/devdocs/types";
import {
  CodeSnippet,
  HowToSection,
  inlineCodeFromTicks,
  SectionTitleRow,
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
            Docs for <strong>CLI v{CLI_VERSION}</strong>. Run{" "}
            <code>localpulse --version</code> to check your install.
          </p>
          <p class="mcp-body">
            The <code>localpulse</code> CLI is a public, read-only client
            published to npm as <code>@localpulse/cli</code>. No token or login
            is required.
          </p>

          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Zero-install via bunx</h3>
            <CodeSnippet
              code={`bunx @localpulse/cli cities
bunx @localpulse/cli events list --city amsterdam`}
              label="bunx usage"
              lang="bash"
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
          </div>

          <div class="mcp-stack" style="gap: 10px;">
            <h3 class="mcp-subsection-title">Global install</h3>
            <CodeSnippet
              code={`bun add -g @localpulse/cli
localpulse --version`}
              label="global install"
              lang="bash"
              runWithoutScrollJump={props.runWithoutScrollJump}
            />
          </div>
        </div>
      </section>
    </Show>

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
                        {inlineCodeFromTicks(f.description)}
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
                        {inlineCodeFromTicks(row.description)}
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

    <Show when={props.activeSection() === "cli-explain-readonly"}>
      <section id="cli-explain-readonly">
        <SectionTitleRow
          title="Read-only catalog CLI"
          prevSection={props.prevSection()}
          nextSection={props.nextSection()}
          onNavigate={props.setActiveSection}
        />
        <div class="mcp-section-surface mcp-prose space-y-4">
          <For each={CLI_EXPLAIN_READONLY}>
            {(paragraph) => (
              <p class="mcp-body">{inlineCodeFromTicks(paragraph)}</p>
            )}
          </For>
        </div>
      </section>
    </Show>
  </>
);
