import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import AuthModal from './AuthModal';

let loadingValue = false;
let signingInValue: string | null = null;
const handleOAuthMock = vi.fn();

vi.mock('@/hooks/useOAuthSignIn', () => ({
  useOAuthSignIn: () => ({
    loading: () => loadingValue,
    error: () => null,
    signingIn: () => signingInValue,
    handleOAuth: handleOAuthMock,
  }),
}));

vi.mock('@/stores/auth', () => ({
  signInWithMagicLink: vi.fn(),
}));

describe('AuthModal (compact)', () => {
  beforeEach(() => {
    loadingValue = false;
    signingInValue = null;
    handleOAuthMock.mockReset();
  });

  it('triggers google sign in from compact modal', () => {
    render(() => (
      <AuthModal
        open={true}
        onOpenChange={() => undefined}
        variant="compact"
        title="Sign In"
        description="Sign in to save your favorite events and upload posters."
      />
    ));

    const button = screen.getByRole('button', { name: /continue with google/i });
    fireEvent.click(button);

    expect(handleOAuthMock).toHaveBeenCalledWith('google');
  });

  it('disables while loading', () => {
    loadingValue = true;

    render(() => (
      <AuthModal
        open={true}
        onOpenChange={() => undefined}
        variant="compact"
        title="Sign In"
        description="Sign in to save your favorite events and upload posters."
      />
    ));

    const button = screen.getByRole('button', { name: /signing in/i });
    expect(button).toBeDisabled();
  });
});
