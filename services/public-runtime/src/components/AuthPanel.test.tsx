import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import AuthPanel from './AuthPanel';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; class?: string; children: Element }) => (
    <a href={props.href} class={props.class}>{props.children}</a>
  ),
}));

const signInMock = vi.fn();
let loadingValue = false;
let errorValue: string | null = null;

vi.mock('@/stores/auth', () => ({
  signIn: (...args: unknown[]) => signInMock(...args),
  useAuth: () => ({
    loading: () => loadingValue,
    error: () => errorValue,
  }),
  isAuthBypassed: () => false,
}));

describe('AuthPanel', () => {
  beforeEach(() => {
    loadingValue = false;
    errorValue = null;
    signInMock.mockReset();
  });

  it('renders compact variant with sign-in button', () => {
    render(() => <AuthPanel variant="compact" />);

    expect(screen.getByRole('button', { name: /^sign in$/i })).toBeInTheDocument();
  });

  it('renders full variant with sign-in button and privacy/terms links', () => {
    render(() => <AuthPanel />);

    expect(screen.getByRole('button', { name: /sign in/i })).toBeInTheDocument();
    expect(screen.getByText(/privacy policy/i)).toBeInTheDocument();
    expect(screen.getByText(/terms/i)).toBeInTheDocument();
  });

  it('calls signIn when compact sign-in button is clicked', () => {
    render(() => <AuthPanel variant="compact" />);

    const button = screen.getByRole('button', { name: /sign in/i });
    fireEvent.click(button);

    expect(signInMock).toHaveBeenCalled();
  });

  it('calls signIn when full sign-in button is clicked', () => {
    render(() => <AuthPanel />);

    const button = screen.getByRole('button', { name: /sign in/i });
    fireEvent.click(button);

    expect(signInMock).toHaveBeenCalled();
  });

  it('shows loading text when loading', () => {
    loadingValue = true;

    render(() => <AuthPanel variant="compact" />);

    const button = screen.getByRole('button', { name: /signing in/i });
    expect(button).toBeInTheDocument();
  });

  it('disables button while loading', () => {
    loadingValue = true;

    render(() => <AuthPanel variant="compact" />);

    const button = screen.getByRole('button', { name: /signing in/i });
    expect(button).toBeDisabled();
  });

  it('does not mask unrelated numeric error messages', () => {
    errorValue = 'Venue capacity: 567';

    render(() => <AuthPanel variant="compact" />);
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    expect(screen.getByText('Venue capacity: 567')).toBeInTheDocument();
  });

  it('still masks standalone 5xx status errors', () => {
    errorValue = '503';

    render(() => <AuthPanel variant="compact" />);
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    expect(screen.getByText('Something went wrong. Please try again.')).toBeInTheDocument();
  });

  it('still masks explicit HTTP 5xx status errors', () => {
    errorValue = 'HTTP 503 from auth backend';

    render(() => <AuthPanel variant="compact" />);
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    expect(screen.getByText('Something went wrong. Please try again.')).toBeInTheDocument();
  });
});
