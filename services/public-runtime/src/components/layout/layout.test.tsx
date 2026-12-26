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

  it('renders city feeds with external links so the SPA router does not hijack them', () => {
    render(() => <Footer cityName="Amsterdam" citySlug="amsterdam" timezoneNote="All times are Dutch local time" />);

    expect(screen.getByRole('heading', { name: /feeds and mcp/i })).toBeInTheDocument();

    const icsLink = screen.getByRole('link', { name: /localpulse\.nl\/amsterdam\.ics/i });
    expect(icsLink).toHaveAttribute('href', '/amsterdam.ics');
    expect(icsLink.getAttribute('rel')).toContain('external');

    const jsonLink = screen.getByRole('link', { name: /localpulse\.nl\/amsterdam\.json/i });
    expect(jsonLink).toHaveAttribute('href', '/amsterdam.json');
    expect(jsonLink.getAttribute('rel')).toContain('external');

    expect(screen.getByRole('button', { name: /copy mcp endpoint url/i })).toHaveTextContent('localpulse.nl/mcp');
    expect(screen.getByRole('link', { name: /^about$/i })).toHaveAttribute('href', '/about');
    expect(screen.getByRole('link', { name: /^cli & mcp$/i })).toHaveAttribute('href', '/dev');
    expect(screen.getByRole('link', { name: /^privacy$/i })).toHaveAttribute('href', '/privacy');
    expect(screen.getByRole('link', { name: /^terms$/i })).toHaveAttribute('href', '/terms');
    expect(screen.getByText('All times are Dutch local time')).toBeInTheDocument();
  });

  it('hides the decorative canal edge from assistive technology', () => {
    const { container } = render(() => <Footer />);
    expect(container.querySelector('footer > canvas')).toHaveAttribute('aria-hidden', 'true');
  });

  it('renders catalog.json on pages without a specific city', () => {
    render(() => <Footer />);

    const catalogLink = screen.getByRole('link', { name: /localpulse\.nl\/catalog\.json/i });
    expect(catalogLink).toHaveAttribute('href', '/catalog.json');
    expect(catalogLink.getAttribute('rel')).toContain('external');
  });
});
