import { render, screen } from '@solidjs/testing-library';
import type { JSX } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import NotFound from './NotFound';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; class?: string; children: JSX.Element }) => (
    <a href={props.href} class={props.class}>
      {props.children}
    </a>
  ),
}));

describe('NotFound', () => {
  it('renders the empty-state copy inside the shared page shell', () => {
    const { container } = render(() => <NotFound />);

    expect(container.querySelector('.event-page')).toBeInTheDocument();
    expect(screen.getByRole('banner')).toBeInTheDocument();
    expect(screen.getByRole('contentinfo')).toBeInTheDocument();
    expect(screen.getByText(/page not found/i)).toBeInTheDocument();
    expect(
      screen.getByText(/doesn't exist or has been moved/i)
    ).toBeInTheDocument();
    expect(container.querySelector('main canvas.ink-vignette')).toHaveAttribute('aria-hidden', 'true');
    expect(screen.getByRole('link', { name: /back to events/i })).toHaveAttribute('href', '/');
  });
});
