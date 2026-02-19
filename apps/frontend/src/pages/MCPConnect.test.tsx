import { fireEvent, render, screen } from '@solidjs/testing-library';
import { afterEach, describe, expect, it, vi } from 'vitest';
import MCPConnect, { resolveActiveNavSection, resolveMcpDeployment } from './MCPConnect';

vi.mock('@/stores/auth', () => ({
  useAuth: () => ({
    session: () => null,
    isAuthenticated: () => false,
  }),
}));

vi.mock('@/lib/api/mcp', () => ({
  listMcpTokens: vi.fn(async () => []),
  createMcpToken: vi.fn(),
}));

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('resolveMcpDeployment', () => {
  it('returns local deployment info for localhost', () => {
    expect(resolveMcpDeployment('http://localhost:3000', 'localhost')).toEqual({
      environment: 'local',
      label: 'Local',
      endpoint: 'http://localhost:3000/mcp',
    });
  });

  it('returns staging deployment info for staging hostnames', () => {
    expect(resolveMcpDeployment('https://staging.localpulse.nl', 'staging.localpulse.nl')).toEqual({
      environment: 'staging',
      label: 'Staging',
      endpoint: 'https://staging.localpulse.nl/mcp',
    });
  });

  it('pins production endpoint to canonical production MCP URL', () => {
    expect(resolveMcpDeployment('https://www.localpulse.nl', 'www.localpulse.nl')).toEqual({
      environment: 'production',
      label: 'Production',
      endpoint: 'https://localpulse.nl/mcp',
    });
  });
});

describe('resolveActiveNavSection', () => {
  it('keeps hash target active at bottom when that target is visible', () => {
    const sectionIds = ['overview', 'errors', 'faq'] as const;
    const sections = [
      { id: 'overview', offsetTop: 254, isVisible: false },
      { id: 'errors', offsetTop: 4955, isVisible: true },
      { id: 'faq', offsetTop: 5555, isVisible: true },
    ] as const;

    expect(resolveActiveNavSection(sectionIds, sections, 4907, 900, 5807, '#errors')).toBe(
      'errors'
    );
  });

  it('falls back to last section at bottom when hash target is not visible', () => {
    const sectionIds = ['overview', 'errors', 'faq'] as const;
    const sections = [
      { id: 'overview', offsetTop: 254, isVisible: false },
      { id: 'errors', offsetTop: 4955, isVisible: true },
      { id: 'faq', offsetTop: 5555, isVisible: true },
    ] as const;

    expect(resolveActiveNavSection(sectionIds, sections, 4907, 900, 5807, '#overview')).toBe(
      'faq'
    );
  });
});

describe('MCPConnect', () => {
  it('renders documentation-first layout and unauthenticated fallback', () => {
    render(() => <MCPConnect />);

    expect(screen.getByRole('heading', { name: /local pulse mcp api reference/i })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /sign in then open token setup/i }).length).toBeGreaterThan(0);
    expect(screen.getByRole('heading', { name: /tool reference/i })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: /page contents/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /contents/i })).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('button', { name: /sign in then open token setup/i })[0]);
    expect(screen.getByRole('heading', { name: /token setup dialog/i })).toBeInTheDocument();
    expect(
      screen.getByText(/sign in from the website header, then open this dialog and click the button/i)
    ).toBeInTheDocument();
  });

  it('keeps code snippet containers constrained to section width', () => {
    const { container } = render(() => <MCPConnect />);
    const snippets = Array.from(container.querySelectorAll('.mcp-code'));
    expect(snippets.length).toBeGreaterThan(0);
    for (const snippet of snippets) {
      expect(snippet.className).toContain('w-full');
    }
  });

  it('restores scroll position after toggling message envelope details', () => {
    render(() => <MCPConnect />);

    vi.useFakeTimers();

    const originalScrollYDescriptor = Object.getOwnPropertyDescriptor(window, 'scrollY');
    let mockedScrollY = 720;

    Object.defineProperty(window, 'scrollY', {
      configurable: true,
      get: () => mockedScrollY,
    });

    const scrollToSpy = vi
      .spyOn(window, 'scrollTo')
      .mockImplementation((options: ScrollToOptions | number, y?: number) => {
      if (typeof options === 'object' && options !== null) {
        mockedScrollY = Number(options.top ?? mockedScrollY);
        return;
      }
      if (typeof y === 'number') {
        mockedScrollY = y;
      }
      });

    try {
      fireEvent.click(screen.getByRole('button', { name: /show message envelope example/i }));
      mockedScrollY = 0;

      vi.advanceTimersByTime(400);

      expect(scrollToSpy).toHaveBeenCalledWith({ top: 720, left: 0, behavior: 'auto' });
    } finally {
      if (originalScrollYDescriptor) {
        Object.defineProperty(window, 'scrollY', originalScrollYDescriptor);
      }
    }
  });

  it('restores scroll position after toggling tool and faq accordion items', () => {
    render(() => <MCPConnect />);

    vi.useFakeTimers();

    const originalScrollYDescriptor = Object.getOwnPropertyDescriptor(window, 'scrollY');
    let mockedScrollY = 910;

    Object.defineProperty(window, 'scrollY', {
      configurable: true,
      get: () => mockedScrollY,
    });

    const scrollToSpy = vi
      .spyOn(window, 'scrollTo')
      .mockImplementation((options: ScrollToOptions | number, y?: number) => {
        if (typeof options === 'object' && options !== null) {
          mockedScrollY = Number(options.top ?? mockedScrollY);
          return;
        }
        if (typeof y === 'number') {
          mockedScrollY = y;
        }
      });

    try {
      fireEvent.click(screen.getByRole('button', { name: /lp\.capabilities\.get/i }));
      mockedScrollY = 0;
      vi.advanceTimersByTime(400);

      fireEvent.click(screen.getByRole('button', { name: /can i publish from mcp\?/i }));
      mockedScrollY = 0;
      vi.advanceTimersByTime(400);

      expect(scrollToSpy).toHaveBeenCalledWith({ top: 910, left: 0, behavior: 'auto' });
      expect(scrollToSpy).toHaveBeenCalledTimes(2);
    } finally {
      if (originalScrollYDescriptor) {
        Object.defineProperty(window, 'scrollY', originalScrollYDescriptor);
      }
    }
  });
});
