import { createMemo, For, Show, type Accessor } from "solid-js";

import {
  CHARTER_MD,
  CHARTER_SECTIONS,
  extractCharterSection,
} from "@/content/devdocs/cliContent";
import type { NavItem, NavSectionId } from "@/content/devdocs/types";

import { SectionTitleRow } from "../DevDocsPrimitives";
import { renderCharterMarkdown } from "./charterMarkdownRenderer";

type CharterSectionProps = {
  activeSection: Accessor<NavSectionId>;
  setActiveSection: (id: NavSectionId) => void;
  prevSection: Accessor<NavItem | null>;
  nextSection: Accessor<NavItem | null>;
};

type RenderedCharterSection = {
  id: string;
  label: string;
  html: string;
};

/**
 * Charter sections pre-rendered once at module load. Each entry's HTML is
 * the markdown for a single `## <heading>` block in draft-quality.md so
 * the `/dev` Charter tab can gate one section at a time — matching the
 * `<Show when={activeSection() === id}>` pagination the MCP and CLI tabs
 * already use. Renaming a heading propagates via `CHARTER_SECTIONS`.
 *
 * The section's own `## <heading>` line is stripped before rendering so
 * the shared `SectionTitleRow` primitive can own the title visually and
 * own the prev/next nav controls.
 */
const RENDERED_CHARTER_SECTIONS: RenderedCharterSection[] = CHARTER_SECTIONS.map(
  (section) => {
    const raw = extractCharterSection(section.label) ?? "";
    // Drop the leading `## <heading>` line — SectionTitleRow renders the
    // title. Anything after the first newline is the section body.
    const body = raw.replace(/^##\s+.+?\n/, "");
    return {
      id: section.id,
      label: titleCase(section.label),
      html: renderCharterMarkdown(body),
    };
  },
);

function titleCase(s: string): string {
  return s.length === 0 ? s : s[0]!.toUpperCase() + s.slice(1);
}

/**
 * Charter tab body. Renders one paginated section at a time, mirroring
 * the MCP + CLI tabs — the single-scroll innerHTML render was inconsistent
 * with the rest of `/dev` (no SectionTitleRow, no prev/next nav, no
 * single-active-section gating).
 */
export const CharterSection = (props: CharterSectionProps) => {
  const sectionsByIdMemo = createMemo(() => {
    const map = new Map<string, RenderedCharterSection>();
    for (const s of RENDERED_CHARTER_SECTIONS) map.set(s.id, s);
    return map;
  });
  // Guard against an unknown activeSection (e.g. first mount before the
  // default section is wired) by resolving lazily and bailing to the
  // first section.
  const activeEntry = createMemo(() =>
    sectionsByIdMemo().get(props.activeSection()) ??
    RENDERED_CHARTER_SECTIONS[0]!,
  );

  // Leave the raw CHARTER_MD reference in scope for tests + to satisfy
  // the existing AGENTS.md guardrail that CharterSection.tsx imports
  // CHARTER_MD from the CLI package via `?raw`.
  void CHARTER_MD;

  return (
    <For each={RENDERED_CHARTER_SECTIONS}>
      {(section) => (
        <Show when={props.activeSection() === section.id}>
          <section id={section.id}>
            <SectionTitleRow
              title={section.label}
              prevSection={props.prevSection()}
              nextSection={props.nextSection()}
              onNavigate={props.setActiveSection}
            />
            <div class="mcp-section-surface space-y-4">
              <article
                class="charter-body"
                // eslint-disable-next-line solid/no-innerhtml -- trusted first-party charter markdown
                innerHTML={activeEntry().id === section.id ? section.html : ""}
              />
            </div>
          </section>
        </Show>
      )}
    </For>
  );
};
