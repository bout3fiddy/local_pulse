import { createSignal, type JSX } from 'solid-js';
import { fireEvent, render, screen } from '@solidjs/testing-library';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { THEME_STORAGE_KEY, initTheme } from '@/lib/theme';
import Header from './Header';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; class?: string; children: JSX.Element; 'aria-label'?: string }) => (
    <a href={props.href} class={props.class} aria-label={props['aria-label']}>
      {props.children}
    </a>
  ),
}));

describe('Header', () => {
  beforeEach(() => {
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
    initTheme();
  });

  it('renders brand link, read-only site navigation links, and theme toggle', () => {
    render(() => <Header />);

    expect(screen.getByRole('link', { name: /local pulse/i })).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', { name: /^about$/i })).toHaveAttribute('href', '/about');
    expect(screen.getByRole('link', { name: /^cli & mcp$/i })).toHaveAttribute('href', '/dev');
    expect(screen.getByRole('button', { name: /switch to light theme/i })).toBeInTheDocument();
  });

  it('is always visible unless a page asks it to emerge', () => {
    render(() => <Header />);
    const header = screen.getByRole('banner');
    expect(header).toHaveClass('site-header');
    expect(header).not.toHaveClass('site-header--emergent');
  });

  it('emerges when revealed and stays reachable by keyboard before that', () => {
    const [revealed, setRevealed] = createSignal(false);
    render(() => <Header emergent revealed={revealed()} />);
    const header = screen.getByRole('banner');
    expect(header).toHaveClass('site-header--emergent');
    expect(header).not.toHaveClass('site-header--revealed');
    expect(screen.getByRole('link', { name: /^about$/i })).toBeInTheDocument();

    setRevealed(true);
    expect(header).toHaveClass('site-header--revealed');
  });

  it('toggles between dark and light themes and persists to localStorage', () => {
    render(() => <Header />);

    const toggle = screen.getByRole('button', { name: /switch to light theme/i });
    expect(document.documentElement.dataset.theme).toBe('dark');

    fireEvent.click(toggle);
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('light');
    expect(screen.getByRole('button', { name: /switch to dark theme/i })).toBeInTheDocument();

    fireEvent.click(toggle);
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark');
  });
});
