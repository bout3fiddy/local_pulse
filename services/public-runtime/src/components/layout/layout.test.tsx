import type { JSX } from 'solid-js';
import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import Layout from './Layout';
import Footer from './Footer';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; class?: string; children: JSX.Element }) => (
    <a href={props.href} class={props.class}>
      {props.children}
    </a>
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

  it('renders two-band feeds and site links footer', () => {
    render(() => <Footer cityName="Amsterdam" citySlug="amsterdam" timezoneNote="All times are Dutch local time" />);

    expect(screen.getByRole('heading', { name: /feeds and mcp/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /localpulse\.nl\/amsterdam\.ics/i })).toHaveAttribute('href', '/amsterdam.ics');
    expect(screen.getByRole('link', { name: /localpulse\.nl\/amsterdam\.json/i })).toHaveAttribute('href', '/amsterdam.json');
    expect(screen.getByRole('link', { name: /localpulse\.nl\/mcp/i })).toHaveAttribute('href', '/mcp');
    expect(screen.getByRole('link', { name: /^about$/i })).toHaveAttribute('href', '/about');
    expect(screen.getByRole('link', { name: /^cli & mcp$/i })).toHaveAttribute('href', '/dev');
    expect(screen.getByRole('link', { name: /^privacy$/i })).toHaveAttribute('href', '/privacy');
    expect(screen.getByRole('link', { name: /^terms$/i })).toHaveAttribute('href', '/terms');
    expect(screen.getByText('All times are Dutch local time')).toBeInTheDocument();
  });
});
