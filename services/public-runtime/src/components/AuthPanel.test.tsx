import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import AuthPanel from './AuthPanel';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; class?: string; children: Element }) => (
    <a href={props.href} class={props.class}>{props.children}</a>
  ),
}));

vi.mock('@/stores/auth', () => ({
  useAuth: () => ({
    error: () => null,
  }),
  isAuthBypassed: () => false,
}));

describe('AuthPanel', () => {
  it('renders hanko-auth element and legal links', () => {
    render(() => <AuthPanel />);

    expect(document.querySelector('hanko-auth')).toBeInTheDocument();
    expect(screen.getByText(/privacy policy/i)).toBeInTheDocument();
    expect(screen.getByText(/terms/i)).toBeInTheDocument();
  });
});
