import { fireEvent, render, screen } from "@solidjs/testing-library";
import { Route, Router } from "@solidjs/router";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import DevDocs, {
  resolveActiveNavSection,
  resolveMcpDeployment,
  resolveTabFromHash,
} from "./DevDocs";
import { refCommandSectionId } from "@/content/devdocs/cliContent";

beforeAll(() => {
  if (!globalThis.ResizeObserver) {
    globalThis.ResizeObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
    } as unknown as typeof ResizeObserver;
  }
  if (!HTMLElement.prototype.scrollIntoView) {
    HTMLElement.prototype.scrollIntoView = () => {};
  }
});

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
  it("keeps hash target active at bottom when visible", () => {
    const sectionIds = [
      "mcp-tutorial-first-query",
      "mcp-ref-tools",
      "mcp-explain-readonly",
    ] as const;
    const sections = [
      { id: "mcp-tutorial-first-query", offsetTop: 254, isVisible: false },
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
});

describe("resolveTabFromHash", () => {
  it("routes mcp hashes to the mcp tab", () => {
    expect(resolveTabFromHash("#mcp-tutorial-first-query")).toEqual({
      tab: "mcp",
      section: "mcp-tutorial-first-query",
    });
  });

  it("routes per-command cli sub-page hashes to the cli tab", () => {
    const subId = refCommandSectionId("events.list");
    expect(resolveTabFromHash(`#${subId}`)).toEqual({
      tab: "cli",
      section: subId,
    });
  });

  it("returns null for empty or unknown hashes", () => {
    expect(resolveTabFromHash("")).toBeNull();
    expect(resolveTabFromHash("#no-such-section")).toBeNull();
  });
});

describe("DevDocs", () => {
  it("renders read-only CLI & MCP docs with no auth or token controls", () => {
    renderDevDocs();

    expect(
      screen.getByRole("heading", { name: /cli & mcp reference/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /connect an mcp client/i }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/cli token setup/i)).not.toBeInTheDocument();
  });

  it("switches to CLI tab and shows read-only commands in sidebar", () => {
    const { container } = renderDevDocs();
    fireEvent.click(screen.getAllByRole("button", { name: /^cli$/i })[0]!);

    expect(container.querySelector('a[href="#cli-ref-commands:cities"]')).toBeTruthy();
    expect(container.querySelector('a[href="#cli-ref-commands:events.list"]')).toBeTruthy();
    expect(container.querySelector('a[href="#cli-ref-commands:events.show"]')).toBeTruthy();
    expect(container.querySelector('a[href="#cli-ref-commands:config"]')).toBeTruthy();
  });
});
