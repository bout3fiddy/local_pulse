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
  it("mounts the Install tutorial with CLI version", () => {
    const { container } = renderForSection("cli-tutorial-install");
    expect(container.querySelector("section#cli-tutorial-install")).toBeTruthy();
    const text = container.textContent ?? "";
    expect(text).toContain("bun add -g @localpulse/cli");
    expect(text).toContain("bunx @localpulse/cli cities");
    expect(text).toContain(CLI_VERSION);
  });

  it("lists every read-only CLI command in the Reference overview", () => {
    const { container } = renderForSection("cli-ref-commands");
    const text = container.textContent ?? "";
    expect(text).toContain("cities [options]");
    expect(text).toContain("events list [options]");
    expect(text).toContain("events show <poster_id> [options]");
    expect(text).toContain("config [set api-url <url> | reset]");
  });

  it("renders a single CommandCard for events.list", () => {
    const { container } = renderForSection(refCommandSectionId("events.list"));
    const text = container.textContent ?? "";
    expect(text).toContain("localpulse events list [options]");
  });
});

describe("CLI_NAV_ITEMS & buildAgentReference", () => {
  it("contains only read-only CLI commands", () => {
    const ids = new Set(COMMANDS.map((c) => c.id));
    expect(ids.has("cities")).toBe(true);
    expect(ids.has("events.list")).toBe(true);
    expect(ids.has("events.show")).toBe(true);
    expect(ids.has("config")).toBe(true);
    expect(ids.has("events.publish")).toBe(false);
    expect(ids.has("events.search")).toBe(false);

    expect(CLI_NAV_ITEMS.some((i) => i.id === "cli-howto-list")).toBe(true);
  });

  it("builds read-only agent reference with MCP endpoint", () => {
    const ref = buildAgentReference("https://example.test/mcp");
    expect(ref).toContain("MCP Endpoint: https://example.test/mcp");
    expect(ref).toContain("localpulse.cities.list");
    expect(ref).toContain("localpulse.events.list");
    expect(ref).toContain("localpulse.events.get_detail");
  });
});
