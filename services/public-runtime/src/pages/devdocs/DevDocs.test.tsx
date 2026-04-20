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
} from "./DevDocs";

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
      screen.getByRole("navigation", { name: /mcp api contents/i }),
    ).toBeInTheDocument();
    expect(
      screen.getAllByRole("button", { name: /^mcp api$/i }).length,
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
});
