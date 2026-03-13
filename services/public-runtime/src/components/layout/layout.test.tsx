import type { JSX } from 'solid-js';
import { fireEvent, render, screen } from '@solidjs/testing-library';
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

  it('renders flat footer links including MCP', () => {
    render(() => <Footer />);

    const expectedLinks = [
      { name: /^about$/i, href: '/about' },
      { name: /^privacy$/i, href: '/privacy' },
      { name: /^terms$/i, href: '/terms' },
      { name: /^mcp$/i, href: '/mcp-api' },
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
