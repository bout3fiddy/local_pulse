import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import Terms from './Terms';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; children: unknown }) => (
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
    expect(screen.getAllByText(/legal@localpulse\.app/i).length).toBeGreaterThan(0);
  });
});
