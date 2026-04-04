import type { JSX } from 'solid-js';
import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import Layout from './Layout';
import Footer from './Footer';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; children: JSX.Element }) => (
    <a href={props.href}>{props.children}</a>
  ),
}));

vi.mock('@/lib/toast/runtime', async () => (await import('@/test-utils/mockToast')).mockToastStore());

describe('layout components', () => {
  it('renders layout children', () => {
    render(() => (
      <Layout>
        <div data-testid="child" />
      </Layout>
    ));

    expect(screen.getByTestId('child')).toBeInTheDocument();
  });

  it('renders flat footer links including MCP', () => {
    render(() => <Footer />);

    const expectedLinks = [
      { name: /^about$/i, href: '/about' },
      { name: /^privacy$/i, href: '/privacy' },
      { name: /^terms$/i, href: '/terms' },
      { name: /^developers$/i, href: '/dev' },
      { name: /^instagram$/i, href: 'https://www.instagram.com/nanda.swadhin/' },
      { name: /^x$/i, href: 'https://x.com/fiddyresearch' },
    ];

    for (const { name, href } of expectedLinks) {
      expect(screen.getByRole('link', { name })).toHaveAttribute('href', href);
    }

    // No column headings in the flat footer
    expect(screen.queryByRole('heading')).not.toBeInTheDocument();
  });
});
