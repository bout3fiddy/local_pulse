import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import Privacy from './Privacy';

vi.mock('@/components/layout', () => ({
  Header: () => <header data-testid="header" />,
  Footer: () => <footer data-testid="footer" />,
}));

describe('Privacy', () => {
  it('renders the privacy policy heading and effective date', () => {
    render(() => <Privacy />);

    expect(screen.getByRole('heading', { name: /privacy policy/i })).toBeInTheDocument();
    expect(screen.getAllByText(/effective date/i).length).toBeGreaterThan(0);
    // Email is now in mailto: href, not visible text - multiple contact links exist
    const contactLinks = screen.getAllByRole('link', { name: /contact us/i });
    const hasPrivacyEmail = contactLinks.some(
      (link) => link.getAttribute('href') === 'mailto:fiddyresearch@gmail.com'
    );
    expect(hasPrivacyEmail).toBe(true);
  });

  it('renders all section headings', () => {
    render(() => <Privacy />);

    expect(screen.getByText(/1\. Introduction/)).toBeInTheDocument();
    expect(screen.getByText(/2\. Data Controller/)).toBeInTheDocument();
    expect(screen.getByText(/13\. Contact Us/)).toBeInTheDocument();
  });

  it('wraps sections with legal-section class', () => {
    const { container } = render(() => <Privacy />);

    const sections = container.querySelectorAll('.legal-section');
    expect(sections.length).toBe(13);
  });

  it('renders external links with target blank', () => {
    render(() => <Privacy />);

    const apLink = screen.getByRole('link', { name: /autoriteitpersoonsgegevens/i });
    expect(apLink.getAttribute('target')).toBe('_blank');
    expect(apLink.getAttribute('rel')).toContain('noopener');
  });
});
