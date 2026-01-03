import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import LoginModal from './LoginModal';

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

describe('LoginModal', () => {
  beforeEach(() => {
    loadingValue = false;
    signingInValue = null;
    handleOAuthMock.mockReset();
  });

  it('triggers google sign in from compact modal', () => {
    render(() => <LoginModal open={true} onOpenChange={() => undefined} />);

    const button = screen.getByRole('button', { name: /continue with google/i });
    fireEvent.click(button);

    expect(handleOAuthMock).toHaveBeenCalledWith('google');
  });

  it('disables while loading', () => {
    loadingValue = true;

    render(() => <LoginModal open={true} onOpenChange={() => undefined} />);

    const button = screen.getByRole('button', { name: /signing in/i });
    expect(button).toBeDisabled();
  });
});
