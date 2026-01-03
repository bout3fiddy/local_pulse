import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import AuthPanel from './AuthPanel';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; class?: string; children: unknown }) => (
    <a href={props.href} class={props.class}>{props.children}</a>
  ),
}));

const handleOAuthMock = vi.fn();
let loadingValue = false;
let errorValue: string | null = null;
let signingInValue: string | null = null;

vi.mock('@/hooks/useOAuthSignIn', () => ({
  useOAuthSignIn: () => ({
    loading: () => loadingValue,
    error: () => errorValue,
    signingIn: () => signingInValue,
    handleOAuth: handleOAuthMock,
  }),
}));

vi.mock('@/stores/auth', () => ({
  signInWithMagicLink: vi.fn(),
}));

describe('AuthPanel', () => {
  beforeEach(() => {
    loadingValue = false;
    errorValue = null;
    signingInValue = null;
    handleOAuthMock.mockReset();
  });

  it('renders compact variant with only Google button', () => {
    render(() => <AuthPanel variant="compact" />);

    expect(screen.getByRole('button', { name: /continue with google/i })).toBeInTheDocument();
    expect(screen.queryByPlaceholderText(/enter your email/i)).toBeNull();
  });

  it('renders full variant with magic link input and provider icons', () => {
    render(() => <AuthPanel />);

    expect(screen.getByPlaceholderText(/enter your email/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /send magic link/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /sign in with google/i })).toBeInTheDocument();
  });
});
