import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import AuthModal from './AuthModal';

let isMobileValue = false;

vi.mock('@/stores/auth', () => ({
  signIn: vi.fn(),
  useAuth: () => ({
    loading: () => false,
    error: () => null,
  }),
  isAuthBypassed: () => false,
}));

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; class?: string; children: Element }) => (
    <a href={props.href} class={props.class}>{props.children}</a>
  ),
}));

vi.mock('@/design-system/hooks/useMobile', () => ({
  useMobile: () => () => isMobileValue,
}));

describe('AuthModal (compact)', () => {
  beforeEach(() => {
    isMobileValue = false;
  });

  it('renders hanko-auth web component', () => {
    render(() => (
      <AuthModal
        open={true}
        onOpenChange={() => undefined}
      />
    ));

    const hankoAuth = document.querySelector('hanko-auth');
    expect(hankoAuth).toBeInTheDocument();
  });

  it('renders close button', () => {
    render(() => (
      <AuthModal
        open={true}
        onOpenChange={() => undefined}
      />
    ));

    const closeBtn = screen.getByRole('button', { name: /close/i });
    expect(closeBtn).toBeInTheDocument();
  });

  it('has no heading — hanko-auth component is self-explanatory', () => {
    render(() => (
      <AuthModal
        open={true}
        onOpenChange={() => undefined}
      />
    ));

    expect(screen.queryByRole('heading', { name: /sign in/i })).not.toBeInTheDocument();
  });

  it('keeps contextual title suffix visible on mobile', () => {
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
  });

  it('calls onOpenChange when close button is clicked', () => {
    const onOpenChange = vi.fn();

    render(() => (
      <AuthModal
        open={true}
        onOpenChange={onOpenChange}
      />
    ));

    const closeBtn = screen.getByRole('button', { name: /close/i });
    fireEvent.click(closeBtn);

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});
