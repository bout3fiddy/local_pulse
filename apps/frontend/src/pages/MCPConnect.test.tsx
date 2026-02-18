import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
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

describe('MCPConnect', () => {
  it('renders documentation-first layout and unauthenticated fallback', () => {
    render(() => <MCPConnect />);

    expect(screen.getByRole('heading', { name: /mcp api documentation/i })).toBeInTheDocument();
    expect(
      screen.getByText(/sign in first, then return to this page to create a write token/i)
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /tool reference/i })).toBeInTheDocument();
  });
});
