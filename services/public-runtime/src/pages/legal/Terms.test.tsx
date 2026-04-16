import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import Terms from './Terms';

vi.mock('@/components/layout', () => ({
  Header: () => <header data-testid="header" />,
  Footer: () => <footer data-testid="footer" />,
}));

describe('Terms', () => {
  it('renders the terms of service content', () => {
    render(() => <Terms />);

    expect(screen.getByRole('heading', { name: /terms of service/i })).toBeInTheDocument();
    expect(screen.getAllByText(/effective date/i).length).toBeGreaterThan(0);
    // Email is now in mailto: href, not visible text - multiple contact links exist
    const contactLinks = screen.getAllByRole('link', { name: /contact us/i });
    const hasLegalEmail = contactLinks.some(
      (link) => link.getAttribute('href') === 'mailto:fiddyresearch@gmail.com'
    );
    expect(hasLegalEmail).toBe(true);
  });

  it('renders all section headings', () => {
    render(() => <Terms />);

    expect(screen.getByText(/1\. Acceptance of Terms/)).toBeInTheDocument();
    expect(screen.getByText(/2\. Description of Service/)).toBeInTheDocument();
    expect(screen.getByText(/18\. Contact Us/)).toBeInTheDocument();
  });

  it('wraps sections with legal-section class', () => {
    const { container } = render(() => <Terms />);

    const sections = container.querySelectorAll('.legal-section');
    expect(sections.length).toBe(18);
  });

  it('renders the privacy policy link in general provisions', () => {
    render(() => <Terms />);

    const privacyLink = screen.getByRole('link', { name: /privacy policy/i });
    expect(privacyLink).toBeInTheDocument();
    expect(privacyLink.getAttribute('href')).toBe('/privacy');
  });

  it('renders external links with target blank', () => {
    render(() => <Terms />);

    const odrLink = screen.getByRole('link', { name: /https:\/\/ec\.europa\.eu/ });
    expect(odrLink.getAttribute('target')).toBe('_blank');
    expect(odrLink.getAttribute('rel')).toContain('noopener');
  });
});
