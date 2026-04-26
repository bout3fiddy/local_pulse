import { fireEvent, render, screen } from "@solidjs/testing-library";
import { Route, Router } from "@solidjs/router";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

// TabsIndicator uses ResizeObserver internally (via @kobalte/core)
beforeAll(() => {
  if (!globalThis.ResizeObserver) {
    globalThis.ResizeObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
    } as unknown as typeof ResizeObserver;
  }
  // Router calls el.scrollIntoView() on hash navigation; JSDOM lacks it.
  if (!HTMLElement.prototype.scrollIntoView) {
    HTMLElement.prototype.scrollIntoView = () => {};
  }
});
import DevDocs, {
  resolveActiveNavSection,
  resolveMcpDeployment,
  resolveTabFromHash,
} from "./DevDocs";
import { refCommandSectionId } from "@/content/devdocs/cliContent";

vi.mock("@/stores/auth", () => ({
  useAuth: () => ({
    user: () => null,
    profile: () => null,
    loading: () => false,
    initialized: () => true,
    session: () => null,
    isAuthenticated: () => false,
    authEvent: () => null,
  }),
  getAccessToken: () => null,
  isAuthBypassed: () => false,
}));

vi.mock("@/lib/api/mcp", () => ({
  listCliTokens: vi.fn(async () => []),
  createCliToken: vi.fn(),
  revokeCliToken: vi.fn(),
}));

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const renderDevDocs = () =>
  render(() => (
    <Router root={(props) => props.children}>
      <Route path="/" component={DevDocs} />
    </Router>
  ));

describe("resolveMcpDeployment", () => {
  it("returns local deployment info for localhost", () => {
    expect(resolveMcpDeployment("http://localhost:3000", "localhost")).toEqual({
      environment: "local",
      label: "Local",
      endpoint: "http://localhost:3000/mcp",
    });
  });

  it("pins production endpoint to canonical production MCP URL", () => {
    expect(
      resolveMcpDeployment("https://www.localpulse.nl", "www.localpulse.nl"),
    ).toEqual({
      environment: "production",
      label: "Production",
      endpoint: "https://localpulse.nl/mcp",
    });
  });
});

describe("resolveActiveNavSection", () => {
  it("keeps hash target active at bottom when that target is visible", () => {
    const sectionIds = [
      "mcp-tutorial-first-search",
      "mcp-ref-tools",
      "mcp-explain-readonly",
    ] as const;
    const sections = [
      { id: "mcp-tutorial-first-search", offsetTop: 254, isVisible: false },
      { id: "mcp-ref-tools", offsetTop: 4955, isVisible: true },
      { id: "mcp-explain-readonly", offsetTop: 5555, isVisible: true },
    ] as const;

    expect(
      resolveActiveNavSection(
        sectionIds,
        sections,
        4907,
        900,
        5807,
        "#mcp-ref-tools",
      ),
    ).toBe("mcp-ref-tools");
  });

  it("falls back to last section at bottom when hash target is not visible", () => {
    const sectionIds = [
      "mcp-tutorial-first-search",
      "mcp-ref-tools",
      "mcp-explain-readonly",
    ] as const;
    const sections = [
      { id: "mcp-tutorial-first-search", offsetTop: 254, isVisible: false },
      { id: "mcp-ref-tools", offsetTop: 4955, isVisible: true },
      { id: "mcp-explain-readonly", offsetTop: 5555, isVisible: true },
    ] as const;

    expect(
      resolveActiveNavSection(
        sectionIds,
        sections,
        4907,
        900,
        5807,
        "#mcp-tutorial-first-search",
      ),
    ).toBe("mcp-explain-readonly");
  });
});

describe("resolveTabFromHash", () => {
  it("routes mcp hashes to the mcp tab", () => {
    expect(resolveTabFromHash("#mcp-tutorial-first-search")).toEqual({
      tab: "mcp",
      section: "mcp-tutorial-first-search",
    });
  });

  it("routes top-level cli hashes to the cli tab", () => {
    expect(resolveTabFromHash("#cli-tutorial-install")).toEqual({
      tab: "cli",
      section: "cli-tutorial-install",
    });
  });

  it("routes per-command cli sub-page hashes to the cli tab", () => {
    // Regression for PR #136 Codex finding: /dev#cli-ref-commands:events.search
    // must land on the CLI tab with the search command active, not the
    // default MCP tab.
    const subId = refCommandSectionId("events.search");
    expect(resolveTabFromHash(`#${subId}`)).toEqual({
      tab: "cli",
      section: subId,
    });
  });

  it("returns null for empty or unknown hashes", () => {
    expect(resolveTabFromHash("")).toBeNull();
    expect(resolveTabFromHash("#")).toBeNull();
    expect(resolveTabFromHash("#no-such-section")).toBeNull();
  });
});

describe("DevDocs", () => {
  it("renders documentation-first layout with sidebar switcher", () => {
    renderDevDocs();

    expect(
      screen.getByRole("heading", { name: /developer reference/i }),
    ).toBeInTheDocument();
    // Default MCP tab lands on the Tutorial section.
    expect(
      screen.getByRole("heading", { name: /your first mcp search/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("navigation", { name: /mcp contents/i }),
    ).toBeInTheDocument();
    expect(
      screen.getAllByRole("button", { name: /^mcp$/i }).length,
    ).toBeGreaterThan(0);
    expect(
      screen.getAllByRole("button", { name: /^cli$/i }).length,
    ).toBeGreaterThan(0);
  });

  it("keeps code snippet containers constrained to section width", () => {
    const { container } = renderDevDocs();
    const snippets = Array.from(container.querySelectorAll(".mcp-code"));
    expect(snippets.length).toBeGreaterThan(0);
    for (const snippet of snippets) {
      expect(snippet.className).toContain("w-full");
    }
  });

  it("navigates between sections via sidebar links", () => {
    renderDevDocs();

    // Jump to Tools (Reference quadrant) via sidebar nav.
    fireEvent.click(screen.getByRole("link", { name: /^tools$/i }));
    expect(
      screen.getByRole("heading", { name: /^tools$/i }),
    ).toBeInTheDocument();

    // Jump to the Why MCP is read-only section (Explanation quadrant).
    fireEvent.click(
      screen.getByRole("link", { name: /why mcp is read-only/i }),
    );
    expect(
      screen.getByRole("heading", { name: /why mcp is read-only/i }),
    ).toBeInTheDocument();
  });

  it("renders quadrant group headers in the sidebar", () => {
    const { container } = renderDevDocs();
    const headers = container.querySelectorAll(".mcp-quadrant-group-header");
    const labels = Array.from(headers).map((el) => el.textContent?.trim());
    expect(labels).toContain("Tutorial");
    expect(labels).toContain("How-to");
    expect(labels).toContain("Reference");
    expect(labels).toContain("Explanation");
  });

  it("renders nested per-command entries under 'All commands' in the sidebar", () => {
    // Regression for PR #136 redesign: commands should appear as short
    // nested links in the sidebar, grouped under their CLI parent (auth /
    // drafts / config) with indent depth 1 (parents) or 2 (subcommands).
    const { container } = renderDevDocs();
    fireEvent.click(screen.getAllByRole("button", { name: /^cli$/i })[0]!);

    // Parent commands render at depth 1 with short labels. Parents with
    // subcommands (drafts) also carry a disclosure chevron, so assert
    // containment rather than equality.
    const draftsLink = container.querySelector(
      'a[href="#cli-ref-commands:drafts"]',
    );
    expect(draftsLink?.textContent).toContain("drafts");
    expect(draftsLink?.getAttribute("data-depth")).toBe("1");

    // Subcommands render at depth 2, short-labeled.
    const draftsLintLink = container.querySelector(
      'a[href="#cli-ref-commands:drafts.lint"]',
    );
    expect(draftsLintLink?.textContent?.trim()).toBe("lint");
    expect(draftsLintLink?.getAttribute("data-depth")).toBe("2");

    // Subcommands under the `events` parent (events.publish, events.search,
    // events.edit) land at depth 2.
    const publishLink = container.querySelector(
      'a[href="#cli-ref-commands:events.publish"]',
    );
    expect(publishLink?.textContent?.trim()).toBe("publish");
    expect(publishLink?.getAttribute("data-depth")).toBe("2");
  });

  it("keeps 'All commands' highlighted when viewing any per-command sub-page", () => {
    // Regression for PR #136 Bugbot finding: navigating to
    // cli-ref-commands:events.search must leave "All commands" visibly active
    // in the sidebar (via parent-id prefix match), not orphan the user.
    const { container } = renderDevDocs();
    fireEvent.click(screen.getAllByRole("button", { name: /^cli$/i })[0]!);

    // Click the nested `events.search` sidebar entry.
    const searchLink = container.querySelector(
      'a[href="#cli-ref-commands:events.search"]',
    ) as HTMLElement;
    expect(searchLink).toBeTruthy();
    fireEvent.click(searchLink);

    const allCommandsLink = screen.getByRole("link", {
      name: /^all commands$/i,
    });
    expect(allCommandsLink.className).toContain("mcp-sidebar-link-active");
  });

  it("keeps parent commands highlighted for dot-separated subcommands", () => {
    // Regression for PR #136 Bugbot finding: isSectionActive originally only
    // recognized `:` as the separator, so viewing `cli-ref-commands:drafts.lint`
    // left the `drafts` parent sidebar link unhighlighted (.lint is
    // dot-separated, not colon). Fix extended the check to also treat `.` as a
    // descent separator so both `All commands`, `drafts`, and `lint` stay
    // visibly active in the sidebar.
    const { container } = renderDevDocs();
    fireEvent.click(screen.getAllByRole("button", { name: /^cli$/i })[0]!);

    const lintLink = container.querySelector(
      'a[href="#cli-ref-commands:drafts.lint"]',
    ) as HTMLElement;
    expect(lintLink).toBeTruthy();
    fireEvent.click(lintLink);

    // "All commands" (top-level parent) stays active.
    expect(
      screen
        .getByRole("link", { name: /^all commands$/i })
        .className,
    ).toContain("mcp-sidebar-link-active");

    // `drafts` (intermediate parent command) also stays active.
    const draftsLink = container.querySelector(
      'a[href="#cli-ref-commands:drafts"]',
    );
    expect(draftsLink?.className).toContain("mcp-sidebar-link-active");

    // The exact subcommand is active.
    expect(lintLink.className).toContain("mcp-sidebar-link-active");
  });

  it("collapses the entire command tree when 'All commands' is clicked", () => {
    // Scope queries to the sidebar <nav> — the main content area also
    // renders overview links to each subcommand.
    const { container } = renderDevDocs();
    fireEvent.click(screen.getAllByRole("button", { name: /^cli$/i })[0]!);

    const nav = container.querySelector(
      'nav[aria-label="CLI contents"]',
    ) as HTMLElement;
    expect(nav).toBeTruthy();
    const q = (href: string) => nav.querySelector(`a[href="#${href}"]`);

    const allCommandsLink = q("cli-ref-commands") as HTMLElement;
    expect(allCommandsLink).toBeTruthy();
    expect(allCommandsLink.getAttribute("aria-expanded")).toBe("true");

    // Before collapse, children are present in the sidebar.
    expect(q("cli-ref-commands:drafts")).toBeTruthy();
    expect(q("cli-ref-commands:drafts.lint")).toBeTruthy();
    expect(q("cli-ref-commands:events.publish")).toBeTruthy();

    // Click to collapse — children disappear from the sidebar.
    fireEvent.click(allCommandsLink);
    expect(allCommandsLink.getAttribute("aria-expanded")).toBe("false");
    expect(q("cli-ref-commands:drafts")).toBeFalsy();
    expect(q("cli-ref-commands:drafts.lint")).toBeFalsy();
    expect(q("cli-ref-commands:events.publish")).toBeFalsy();

    // Click again — children return.
    fireEvent.click(allCommandsLink);
    expect(allCommandsLink.getAttribute("aria-expanded")).toBe("true");
    expect(q("cli-ref-commands:drafts.lint")).toBeTruthy();
  });

  it("omits per-command sub-items from the mobile tab strip", () => {
    // Regression for PR #136 Bugbot finding: mobile tab strip was iterating
    // CLI_SECTION_ITEMS (which includes ~17 sub-items) and flooding the
    // horizontal nav. Sub-items carry parentId and must be filtered out.
    const { container } = renderDevDocs();
    fireEvent.click(screen.getAllByRole("button", { name: /^cli$/i })[0]!);
    const mobileTabs = container.querySelectorAll(".mcp-mobile-section-tab");
    const labels = Array.from(mobileTabs).map((el) => el.textContent?.trim());
    expect(labels).toContain("All commands");
    // Short sub-command labels ("login", "lint", "list", "delete", etc.)
    // must NOT leak into the mobile strip.
    const leakyLabels = ["login", "lint", "list", "delete", "guide", "set", "reset"];
    for (const leaky of leakyLabels) {
      expect(labels).not.toContain(leaky);
    }
  });
});
