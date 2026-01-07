import { render, screen } from '@solidjs/testing-library';
import type { JSX } from 'solid-js';
import { describe, expect, it } from 'vitest';
import Terms from './Terms';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; children: JSX.Element }) => (
    <a href={props.href}>{props.children}</a>
  ),
}));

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
});
