import { render, screen } from '@solidjs/testing-library';
import type { JSX } from 'solid-js';
import { describe, expect, it } from 'vitest';
import Privacy from './Privacy';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; children: JSX.Element }) => (
    <a href={props.href}>{props.children}</a>
  ),
}));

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
});
