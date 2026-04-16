import { render } from "@solidjs/testing-library";
import { describe, expect, it } from "vitest";

import { CHARTER_SECTIONS } from "@/content/devdocs/cliContent";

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
  it("renders the full charter with an h2 anchor for every CHARTER_SECTIONS entry", () => {
    const { container } = render(() => <CharterSection />);
    const article = container.querySelector("article.charter-body");
    expect(article).toBeTruthy();
    expect(article?.innerHTML.length).toBeGreaterThan(1000);
    for (const section of CHARTER_SECTIONS) {
      expect(container.querySelector(`h2#${section.id}`), `missing h2#${section.id}`).toBeTruthy();
    }
  });
});
