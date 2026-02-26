import { render, screen } from '@solidjs/testing-library';
import type { JSX } from 'solid-js';
import { describe, expect, it } from 'vitest';
import NotFound from './NotFound';

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; children: JSX.Element }) => (
    <a href={props.href}>{props.children}</a>
  ),
  useLocation: () => ({ pathname: '/missing-page' }),
}));

describe('NotFound', () => {
  it('renders a 404 message with the current path', () => {
    render(() => <NotFound />);

    expect(screen.getByText('404')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /page not found/i })).toBeInTheDocument();
    expect(screen.getByText(/path: \/missing-page/i)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /go home/i })).toHaveAttribute('href', '/');
  });
});
