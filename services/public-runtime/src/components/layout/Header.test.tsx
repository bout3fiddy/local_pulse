import type { JSX } from 'solid-js';
import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import Header from './Header';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; class?: string; children: JSX.Element; 'aria-label'?: string }) => (
    <a href={props.href} class={props.class} aria-label={props['aria-label']}>
      {props.children}
    </a>
  ),
}));

describe('Header', () => {
  it('renders brand link and read-only site navigation links', () => {
    render(() => <Header />);

    expect(screen.getByRole('link', { name: /local pulse/i })).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', { name: /^about$/i })).toHaveAttribute('href', '/about');
    expect(screen.getByRole('link', { name: /^cli & mcp$/i })).toHaveAttribute('href', '/dev');
  });
});
