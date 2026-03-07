import type { JSX } from 'solid-js';
import { fireEvent, render, screen, within } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import Layout from './Layout';
import Footer from './Footer';
import PageContainer from './PageContainer';
import PageHeader from './PageHeader';
import Section from './Section';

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

  it('renders page container and header', () => {
    render(() => (
      <PageContainer maxWidth="md" class="custom">
        <PageHeader title="Title" description="Details" />
      </PageContainer>
    ));

    const title = screen.getByText('Title');
    expect(title).toBeInTheDocument();
    expect(screen.getByText('Details')).toBeInTheDocument();
    expect(title.closest('div')?.className).toContain('mb-8');
  });

  it('renders section wrapper', () => {
    render(() => (
      <Section class="custom-section">
        <div data-testid="section-content" />
      </Section>
    ));

    expect(screen.getByTestId('section-content')).toBeInTheDocument();
    expect(screen.getByTestId('section-content').closest('section')?.className).toContain('custom-section');
  });

  it('triggers privacy settings from footer', () => {
    const onPrivacySettings = vi.fn();
    render(() => <Footer onPrivacySettings={onPrivacySettings} />);

    fireEvent.click(screen.getByRole('button', { name: /privacy settings/i }));

    expect(onPrivacySettings).toHaveBeenCalled();
  });

  it('places MCP link in Developers instead of Legal', () => {
    render(() => <Footer />);

    const developersColumn = screen.getByRole('heading', { name: /developers/i }).closest('.site-footer-column') as HTMLElement | null;
    const legalColumn = screen.getByRole('heading', { name: /legal/i }).closest('.site-footer-column') as HTMLElement | null;

    expect(developersColumn).not.toBeNull();
    expect(legalColumn).not.toBeNull();

    expect(within(developersColumn!).getByRole('link', { name: /connect via mcp/i })).toHaveAttribute('href', '/mcp-api');
    expect(within(legalColumn!).queryByRole('link', { name: /connect via mcp/i })).not.toBeInTheDocument();
  });
});
