import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import AuthModal from './AuthModal';

let loadingValue = false;
let isMobileValue = false;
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

vi.mock('@/hooks/useMobile', () => ({
  useMobile: () => () => isMobileValue,
}));

describe('AuthModal (compact)', () => {
  beforeEach(() => {
    loadingValue = false;
    isMobileValue = false;
    signInMock.mockReset();
  });

  it('triggers sign in from modal', () => {
    render(() => (
      <AuthModal
        open={true}
        onOpenChange={() => undefined}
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
        title="Sign In"
        description="Sign in to save your favorite events and upload posters."
      />
    ));

    const button = screen.getByRole('button', { name: /signing in/i });
    expect(button).toBeDisabled();
  });

  it('hides the heading on mobile while keeping the CTA label', () => {
    isMobileValue = true;

    render(() => (
      <AuthModal
        open={true}
        onOpenChange={() => undefined}
        title="Sign In"
      />
    ));

    expect(screen.queryByRole('heading', { name: /sign in/i })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^sign in$/i })).toHaveTextContent('Sign in');
  });

  it('keeps contextual title suffix visible on mobile without restoring the generic heading', () => {
    isMobileValue = true;

    render(() => (
      <AuthModal
        open={true}
        onOpenChange={() => undefined}
        titleSuffix="to publish your event"
      />
    ));

    expect(screen.queryByRole('heading', { name: /sign in/i })).not.toBeInTheDocument();
    expect(screen.getByText('to publish your event')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^sign in$/i })).toHaveTextContent('Sign in');
  });
});
