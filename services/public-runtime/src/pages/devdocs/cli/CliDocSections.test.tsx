import { render } from "@solidjs/testing-library";
import { createSignal } from "solid-js";
import { describe, expect, it } from "vitest";

import {
  buildAgentReference,
  CLI_NAV_ITEMS,
  CLI_VERSION,
  COMMANDS,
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

  it("auto-renders every CLI command in the Reference section", () => {
    const { container } = renderForSection("cli-ref-commands");
    const text = container.textContent ?? "";
    expect(text).toContain("localpulse publish");
    expect(text).toContain("localpulse drafts edit");
    expect(text).toContain("localpulse drafts lint");
    expect(text).toContain("localpulse search");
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
  it("includes every top-level CLI command, including the four formerly missing ones", () => {
    const ref = buildAgentReference("https://localpulse.nl/mcp");
    expect(ref).toContain("localpulse publish");
    expect(ref).toContain("localpulse drafts list");
    expect(ref).toContain("localpulse drafts create");
    expect(ref).toContain("localpulse drafts guide");
    expect(ref).toContain("localpulse drafts lint");
    expect(ref).toContain("localpulse drafts delete");
    expect(ref).toContain("localpulse search");
    expect(ref).toContain("localpulse edit");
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
