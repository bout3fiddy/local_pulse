import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import AuthModal from './AuthModal';

let loadingValue = false;
const signInMock = vi.fn();

vi.mock('@/stores/auth', () => ({
  signIn: (...args: unknown[]) => signInMock(...args),
  useAuth: () => ({
    loading: () => loadingValue,
    error: () => null,
  }),
  isAuthBypassed: () => false,
}));

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; class?: string; children: Element }) => (
    <a href={props.href} class={props.class}>{props.children}</a>
  ),
}));

describe('AuthModal (compact)', () => {
  beforeEach(() => {
    loadingValue = false;
    signInMock.mockReset();
  });

  it('triggers sign in from compact modal', () => {
    render(() => (
      <AuthModal
        open={true}
        onOpenChange={() => undefined}
        variant="compact"
        title="Sign In"
        description="Sign in to save your favorite events and upload posters."
      />
    ));

    const button = screen.getByRole('button', { name: /sign in/i });
    fireEvent.click(button);

    expect(signInMock).toHaveBeenCalled();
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
