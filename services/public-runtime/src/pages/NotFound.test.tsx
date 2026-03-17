import { render, screen } from '@solidjs/testing-library';
import type { JSX } from 'solid-js';
import { describe, expect, it } from 'vitest';
import NotFound from './NotFound';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; children: JSX.Element }) => (
    <a href={props.href}>{props.children}</a>
  ),
}));

describe('NotFound', () => {
  it('renders the current empty-state copy', () => {
    render(() => <NotFound />);

    expect(screen.getByText(/page not found/i)).toBeInTheDocument();
    expect(
      screen.getByText(/doesn't exist or has been moved/i)
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /back to events/i })).toHaveAttribute('href', '/');
  });
});
