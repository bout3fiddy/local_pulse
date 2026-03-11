import { fireEvent, render, screen } from "@solidjs/testing-library";
import { Route, Router } from "@solidjs/router";
import { afterEach, describe, expect, it, vi } from "vitest";
import MCPConnect, {
  resolveActiveNavSection,
  resolveMcpDeployment,
} from "./MCPConnect";

vi.mock("@/stores/auth", () => ({
  useAuth: () => ({
    user: () => null,
    profile: () => null,
    loading: () => false,
    initialized: () => true,
    session: () => null,
    isAuthenticated: () => false,
  }),
  getAccessToken: () => null,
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

const renderMcpConnect = () =>
  render(() => (
    <Router root={(props) => props.children}>
      <Route path="/" component={MCPConnect} />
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

  it("returns staging deployment info for staging hostnames", () => {
    expect(
      resolveMcpDeployment(
        "https://staging.localpulse.nl",
        "staging.localpulse.nl",
      ),
    ).toEqual({
      environment: "staging",
      label: "Staging",
      endpoint: "https://staging.localpulse.nl/mcp",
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
    const sectionIds = ["overview", "errors", "faq"] as const;
    const sections = [
      { id: "overview", offsetTop: 254, isVisible: false },
      { id: "errors", offsetTop: 4955, isVisible: true },
      { id: "faq", offsetTop: 5555, isVisible: true },
    ] as const;

    expect(
      resolveActiveNavSection(sectionIds, sections, 4907, 900, 5807, "#errors"),
    ).toBe("errors");
  });

  it("falls back to last section at bottom when hash target is not visible", () => {
    const sectionIds = ["overview", "errors", "faq"] as const;
    const sections = [
      { id: "overview", offsetTop: 254, isVisible: false },
      { id: "errors", offsetTop: 4955, isVisible: true },
      { id: "faq", offsetTop: 5555, isVisible: true },
    ] as const;

    expect(
      resolveActiveNavSection(
        sectionIds,
        sections,
        4907,
        900,
        5807,
        "#overview",
      ),
    ).toBe("faq");
  });
});

describe("MCPConnect", () => {
  it("renders documentation-first layout and unauthenticated fallback", () => {
    renderMcpConnect();

    expect(
      screen.getByRole("heading", { name: /local pulse mcp api reference/i }),
    ).toBeInTheDocument();
    expect(
      screen.getAllByRole("button", {
        name: /sign in then open cli token setup/i,
      }).length,
    ).toBeGreaterThan(0);
    expect(
      screen.getByRole("heading", { name: /tool reference/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("navigation", { name: /page contents/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /contents/i }),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getAllByRole("button", {
        name: /sign in then open cli token setup/i,
      })[0],
    );
    expect(
      screen.getByRole("heading", { name: /cli token setup/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /sign in from the website header, then open this dialog and click the button/i,
      ),
    ).toBeInTheDocument();
  });

  it("keeps code snippet containers constrained to section width", () => {
    const { container } = renderMcpConnect();
    const snippets = Array.from(container.querySelectorAll(".mcp-code"));
    expect(snippets.length).toBeGreaterThan(0);
    for (const snippet of snippets) {
      expect(snippet.className).toContain("w-full");
    }
  });

  it("restores scroll position after toggling message envelope details", () => {
    renderMcpConnect();

    vi.useFakeTimers();

    const originalScrollYDescriptor = Object.getOwnPropertyDescriptor(
      window,
      "scrollY",
    );
    let mockedScrollY = 720;

    Object.defineProperty(window, "scrollY", {
      configurable: true,
      get: () => mockedScrollY,
    });

    const scrollToSpy = vi
      .spyOn(window, "scrollTo")
      .mockImplementation((options: ScrollToOptions | number, y?: number) => {
        if (typeof options === "object" && options !== null) {
          mockedScrollY = Number(options.top ?? mockedScrollY);
          return;
        }
        if (typeof y === "number") {
          mockedScrollY = y;
        }
      });

    try {
      fireEvent.click(
        screen.getByRole("button", { name: /show message envelope example/i }),
      );
      mockedScrollY = 0;

      vi.advanceTimersByTime(400);

      expect(scrollToSpy).toHaveBeenCalledWith({
        top: 720,
        left: 0,
        behavior: "auto",
      });
    } finally {
      if (originalScrollYDescriptor) {
        Object.defineProperty(window, "scrollY", originalScrollYDescriptor);
      }
    }
  });

  it("does not force scroll restoration for tool and faq accordion toggles", () => {
    renderMcpConnect();

    vi.useFakeTimers();

    const originalScrollYDescriptor = Object.getOwnPropertyDescriptor(
      window,
      "scrollY",
    );
    let mockedScrollY = 910;

    Object.defineProperty(window, "scrollY", {
      configurable: true,
      get: () => mockedScrollY,
    });

    const scrollToSpy = vi
      .spyOn(window, "scrollTo")
      .mockImplementation((options: ScrollToOptions | number, y?: number) => {
        if (typeof options === "object" && options !== null) {
          mockedScrollY = Number(options.top ?? mockedScrollY);
          return;
        }
        if (typeof y === "number") {
          mockedScrollY = y;
        }
      });

    try {
      fireEvent.click(
        screen.getByRole("button", { name: /lp\.capabilities\.get/i }),
      );
      mockedScrollY = 0;
      vi.advanceTimersByTime(400);

      fireEvent.click(
        screen.getByRole("button", { name: /can mcp submit events\?/i }),
      );
      mockedScrollY = 0;
      vi.advanceTimersByTime(400);

      expect(scrollToSpy).not.toHaveBeenCalled();
    } finally {
      if (originalScrollYDescriptor) {
        Object.defineProperty(window, "scrollY", originalScrollYDescriptor);
      }
    }
  });
});
