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
  it("renders the CLI version in the Install section", () => {
    const { container } = renderForSection("cli-install");
    const banner = container.querySelector(".cli-version-banner");
    expect(banner).toBeTruthy();
    expect(banner?.textContent).toContain(CLI_VERSION);
    expect(banner?.textContent).toContain("localpulse --version");
  });

  it("mounts the Install section when cli-install is active", () => {
    const { container } = renderForSection("cli-install");
    expect(container.querySelector("section#cli-install")).toBeTruthy();
  });

  it("does not mount sections unrelated to the active id", () => {
    const { container } = renderForSection("cli-install");
    expect(container.querySelector("section#cli-publish")).toBeFalsy();
    expect(container.querySelector("section#cli-edit")).toBeFalsy();
  });
});

describe("CLI_NAV_ITEMS", () => {
  it("lists install, auth, drafts (+subs), publish, search, edit, config", () => {
    const ids = CLI_NAV_ITEMS.map((n) => n.id);
    expect(ids).toEqual([
      "cli-install",
      "cli-auth",
      "cli-drafts",
      "cli-drafts-guide",
      "cli-drafts-lint",
      "cli-drafts-delete",
      "cli-publish",
      "cli-search",
      "cli-edit",
      "cli-config",
    ]);
    expect(ids).not.toContain("cli-charter");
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
