import { fireEvent, render, screen } from '@solidjs/testing-library';
import { afterEach, describe, expect, it, vi } from 'vitest';
import MCPConnect from './MCPConnect';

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
  vi.restoreAllMocks();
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

  it('preserves scroll position when toggling message envelope details', () => {
    render(() => <MCPConnect />);

    const originalScrollYDescriptor = Object.getOwnPropertyDescriptor(window, 'scrollY');
    let mockedScrollY = 720;

    Object.defineProperty(window, 'scrollY', {
      configurable: true,
      get: () => mockedScrollY,
    });

    const scrollToSpy = vi.spyOn(window, 'scrollTo').mockImplementation((options?: ScrollToOptions | number) => {
      if (typeof options === 'object' && options && typeof options.top === 'number') {
        mockedScrollY = options.top;
      }
    });

    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((callback: FrameRequestCallback) => {
      mockedScrollY = 0;
      callback(0);
      return 1;
    });

    try {
      fireEvent.click(screen.getByRole('button', { name: /toggle message envelope example/i }));
      expect(scrollToSpy).toHaveBeenCalledWith({ top: 720, left: 0, behavior: 'instant' });
    } finally {
      if (originalScrollYDescriptor) {
        Object.defineProperty(window, 'scrollY', originalScrollYDescriptor);
      }
    }
  });
});
