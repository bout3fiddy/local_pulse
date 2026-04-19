import { render } from "@solidjs/testing-library";
import { createSignal } from "solid-js";
import { describe, expect, it } from "vitest";

import { CHARTER_SECTIONS } from "@/content/devdocs/cliContent";
import type { NavItem, NavSectionId } from "@/content/devdocs/types";

import { CharterSection } from "./CharterSection";
import { renderCharterMarkdown } from "./charterMarkdownRenderer";

describe("renderCharterMarkdown", () => {
  it("renders ## headings as h2 with a slug id and capitalized text", () => {
    const html = renderCharterMarkdown("## architecture\n\nbody text");
    expect(html).toContain('<h2 id="architecture" class="charter-heading">Architecture</h2>');
  });

  it("renders ### headings as h3 with capitalized text", () => {
    const html = renderCharterMarkdown("### banned words\n\nfoo");
    expect(html).toContain('<h3 class="charter-subheading">Banned words</h3>');
  });

  it("drops the top-level h1 (rendered by the page header instead)", () => {
    const html = renderCharterMarkdown("# Local Pulse draft quality charter\n\n## architecture\nbody");
    expect(html).not.toContain("<h1");
    expect(html).toContain('<h2 id="architecture"');
  });

  it("preserves inline code and lists", () => {
    const html = renderCharterMarkdown(
      "- first item with `code`\n- second item\n",
    );
    expect(html).toContain('<ul class="charter-list">');
    expect(html).toContain('<code class="charter-inline-code">code</code>');
  });
});

describe("CharterSection", () => {
  // Minimal harness matching the DevDocs page wiring. Returns helpers for
  // driving `activeSection` so assertions can inspect each rendered
  // section independently — the paginated CharterSection mounts only the
  // active entry.
  function renderCharter(initialId: NavSectionId) {
    const [activeSection, setActiveSection] = createSignal<NavSectionId>(initialId);
    const [prev, setPrev] = createSignal<NavItem | null>(null);
    const [next, setNext] = createSignal<NavItem | null>(null);
    const rendered = render(() => (
      <CharterSection
        activeSection={activeSection}
        setActiveSection={setActiveSection}
        prevSection={prev}
        nextSection={next}
      />
    ));
    return {
      ...rendered,
      activeSection,
      setActiveSection,
      setPrev,
      setNext,
    };
  }

  it("renders only the active section at a time (paginated like CLI/MCP tabs)", () => {
    const first = CHARTER_SECTIONS[0]!;
    const { container, setActiveSection } = renderCharter(first.id as NavSectionId);

    // On first mount, only the first section's surface exists.
    const surfaces = container.querySelectorAll("section[id]");
    expect(surfaces.length).toBe(1);
    expect(surfaces[0]?.id).toBe(first.id);

    // Switching activeSection swaps which entry is mounted.
    const second = CHARTER_SECTIONS[1]!;
    setActiveSection(second.id as NavSectionId);
    const after = container.querySelectorAll("section[id]");
    expect(after.length).toBe(1);
    expect(after[0]?.id).toBe(second.id);
  });

  it("renders a SectionTitleRow with the section label for every charter entry", () => {
    // Walk every section — asserts pagination is wired up for each one
    // without relying on prose copy that may drift.
    for (const section of CHARTER_SECTIONS) {
      const { container, unmount } = renderCharter(section.id as NavSectionId);
      const title = container.querySelector(".mcp-section-title");
      expect(title, `missing SectionTitleRow for ${section.id}`).toBeTruthy();
      const titleLabel = (section.label[0]?.toUpperCase() ?? "") + section.label.slice(1);
      expect(title?.textContent).toContain(titleLabel);
      unmount();
    }
  });

  it("exposes prev/next controls via the SectionTitleRow primitive", () => {
    const first = CHARTER_SECTIONS[0]!;
    const second = CHARTER_SECTIONS[1]!;
    const { container, setPrev, setNext } = renderCharter(second.id as NavSectionId);
    setPrev({ id: first.id as NavSectionId, label: first.label, quadrant: "explanation" });
    setNext(null);
    const nav = container.querySelector(".mcp-inline-nav");
    expect(nav).toBeTruthy();
    const buttons = nav?.querySelectorAll("button") ?? [];
    // Exactly one button when prev exists but next doesn't.
    expect(buttons.length).toBe(1);
  });

  it("charter body article only mounts for the active section", () => {
    const first = CHARTER_SECTIONS[0]!;
    const { container } = renderCharter(first.id as NavSectionId);
    const articles = container.querySelectorAll("article.charter-body");
    expect(articles.length).toBe(1);
    // Non-empty — the extracted section markdown rendered to HTML.
    expect(articles[0]?.innerHTML.length).toBeGreaterThan(0);
  });
});
