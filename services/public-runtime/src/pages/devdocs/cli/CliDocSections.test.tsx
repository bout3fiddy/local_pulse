import { render } from "@solidjs/testing-library";
import { createSignal } from "solid-js";
import { describe, expect, it } from "vitest";

import {
  buildAgentReference,
  CLI_NAV_ITEMS,
  CLI_VERSION,
  COMMANDS,
  refCommandSectionId,
} from "@/content/devdocs/cliContent";
import type { NavItem, NavSectionId } from "@/content/devdocs/types";

import { CliDocSections } from "./CliDocSections";

const DUMMY_NAV: NavItem | null = null;

function renderForSection(section: NavSectionId) {
  const [activeSection] = createSignal<NavSectionId>(section);
  return render(() => (
    <CliDocSections
      activeSection={activeSection}
      setActiveSection={() => {}}
      prevSection={() => DUMMY_NAV}
      nextSection={() => DUMMY_NAV}
      runWithoutScrollJump={(action) => action()}
    />
  ));
}

describe("CliDocSections", () => {
  it("renders the CLI version in the manual Publish tutorial", () => {
    const { container } = renderForSection("cli-tutorial-manual");
    const line = container.querySelector(".cli-version-line");
    expect(line).toBeTruthy();
    expect(line?.textContent).toContain(CLI_VERSION);
    expect(line?.textContent).toContain("localpulse --version");
  });

  it("mounts the Install tutorial when cli-tutorial-install is active", () => {
    const { container } = renderForSection("cli-tutorial-install");
    expect(container.querySelector("section#cli-tutorial-install")).toBeTruthy();
    const text = container.textContent ?? "";
    expect(text).toContain("bun add -g @localpulse/cli");
    expect(text).toContain("bunx @localpulse/cli");
    expect(text).toContain(CLI_VERSION);
  });

  it("renders the Audit checks reference from AUDIT_CHECKS", () => {
    const { container } = renderForSection("cli-ref-audit");
    expect(container.querySelector("section#cli-ref-audit")).toBeTruthy();
    const text = container.textContent ?? "";
    expect(text).toContain("Core fields");
    expect(text).toContain("Embed URL shape");
  });

  it("mounts the Search how-to recipe from EVENTS_SEARCH_COMMAND examples", () => {
    const { container } = renderForSection("cli-howto-search");
    expect(container.querySelector("section#cli-howto-search")).toBeTruthy();
    const text = container.textContent ?? "";
    expect(text).toContain('localpulse events search "amsterdam"');
    expect(text).toContain("--date weekend");
  });

  it("mounts the agent tutorial when cli-tutorial-agent is active", () => {
    const { container } = renderForSection("cli-tutorial-agent");
    expect(container.querySelector("section#cli-tutorial-agent")).toBeTruthy();
    // The agent tutorial heading showcases the self-describing CLI pitch.
    expect(container.textContent).toContain("Have an agent publish for you");
  });

  it("renders every annotated agent step", () => {
    const { container } = renderForSection("cli-tutorial-agent");
    const steps = container.querySelectorAll(".mcp-agent-step");
    // Must cover the full flow: --help → drafts guide → write json →
    // drafts lint → drafts create → publish.
    expect(steps.length).toBeGreaterThanOrEqual(6);
  });

  it("lists every CLI command in the Reference overview", () => {
    const { container } = renderForSection("cli-ref-commands");
    const text = container.textContent ?? "";
    // The overview strips "localpulse " from the pill labels but retains
    // each command's canonical usage — the table and pills together cover
    // every command.
    expect(text).toContain("events publish <event.json>");
    expect(text).toContain("drafts edit <draft_id>");
    expect(text).toContain("drafts lint <event.json>");
    expect(text).toContain("events search <query>");
    expect(text).toContain("Pick a command");
  });

  it("renders a single CommandCard when a per-command sub-page is active", () => {
    const { container } = renderForSection(refCommandSectionId("events.search"));
    const text = container.textContent ?? "";
    // The full `localpulse events search ...` usage line lives inside the
    // CommandCard body. The overview table + blurb should be absent.
    expect(text).toContain("localpulse events search <query> [options]");
    expect(text).not.toContain("Pick a command");
  });

  it("renders the CommandCard for a nested subcommand via dotted id", () => {
    // drafts.lint is a subcommand — sidebar path is `drafts` → `lint`, hash
    // is /dev#cli-ref-commands:drafts.lint.
    const { container } = renderForSection(refCommandSectionId("drafts.lint"));
    const text = container.textContent ?? "";
    expect(text).toContain("localpulse drafts lint");
  });

  it("renders overview-table command rows as hash-anchored links", () => {
    // Regression for PR #136 Codex finding: the overview-table click used a
    // bare <button>, so selecting a command there did not update
    // window.location.hash and deep links weren't shareable. The row must
    // render as an <a href='#cli-ref-commands:<id>'> so the browser updates
    // the URL natively on click.
    const { container } = renderForSection("cli-ref-commands");
    const anchors = container.querySelectorAll(
      "a.cli-ref-command-overview-link",
    );
    expect(anchors.length).toBeGreaterThan(0);
    const hrefs = Array.from(anchors).map((a) => a.getAttribute("href"));
    expect(hrefs).toContain("#cli-ref-commands:events.search");
    expect(hrefs).toContain("#cli-ref-commands:drafts.lint");
  });

  it("renders the Edit-a-draft how-to recipe", () => {
    const { container } = renderForSection("cli-howto-edit-draft");
    expect(container.querySelector("section#cli-howto-edit-draft")).toBeTruthy();
    expect(container.textContent).toContain("drafts edit");
  });

  it("does not mount sections unrelated to the active id", () => {
    const { container } = renderForSection("cli-tutorial-agent");
    expect(container.querySelector("section#cli-ref-commands")).toBeFalsy();
    expect(container.querySelector("section#cli-tutorial-manual")).toBeFalsy();
  });
});

describe("CLI_NAV_ITEMS", () => {
  it("groups sections under the four Divio quadrants", () => {
    const ids = CLI_NAV_ITEMS.map((n) => n.id);
    // Tutorial quadrant
    expect(ids).toContain("cli-tutorial-agent");
    expect(ids).toContain("cli-tutorial-manual");
    // How-to quadrant
    expect(ids).toContain("cli-howto-edit-draft");
    expect(ids).toContain("cli-howto-lint");
    // Reference quadrant
    expect(ids).toContain("cli-ref-commands");
    expect(ids).toContain("cli-ref-exit-codes");
    // Explanation quadrant
    expect(ids).toContain("cli-explain-self-describing");
    expect(ids).toContain("cli-explain-token");
    // Group headers are present so the sidebar can render dividers.
    expect(ids).toContain("cli-group-tutorial");
    expect(ids).toContain("cli-group-howto");
    expect(ids).toContain("cli-group-reference");
    expect(ids).toContain("cli-group-explanation");
  });

  it("tags every section item with a quadrant", () => {
    for (const item of CLI_NAV_ITEMS) {
      expect(item.quadrant).toBeDefined();
    }
  });
});

describe("buildAgentReference", () => {
  it("includes every top-level CLI command", () => {
    const ref = buildAgentReference("https://localpulse.nl/mcp");
    expect(ref).toContain("localpulse events publish");
    expect(ref).toContain("localpulse events search");
    expect(ref).toContain("localpulse events edit");
    expect(ref).toContain("localpulse drafts list");
    expect(ref).toContain("localpulse drafts create");
    expect(ref).toContain("localpulse drafts guide");
    expect(ref).toContain("localpulse drafts lint");
    expect(ref).toContain("localpulse drafts delete");
    expect(ref).toContain("localpulse auth login");
    expect(ref).toContain("localpulse auth status");
    expect(ref).toContain("localpulse auth logout");
    expect(ref).toContain("localpulse config");
    expect(ref).toContain(`CLI: localpulse (v${CLI_VERSION})`);
  });

  it("includes the MCP endpoint passed in", () => {
    const ref = buildAgentReference("https://example.test/mcp");
    expect(ref).toContain("MCP Endpoint: https://example.test/mcp");
  });
});

describe("COMMANDS re-export", () => {
  it("provides access to the CLI docs registry from the frontend", () => {
    const ids = new Set(COMMANDS.map((c) => c.id));
    expect(ids.has("drafts.guide")).toBe(true);
    expect(ids.has("drafts.lint")).toBe(true);
    expect(ids.has("drafts.delete")).toBe(true);
    expect(ids.has("config")).toBe(true);
  });
});
