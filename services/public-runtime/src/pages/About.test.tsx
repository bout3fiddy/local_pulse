import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import About from './About';

vi.mock('@solidjs/router', () => ({
  useNavigate: () => vi.fn(),
}));

vi.mock('@/components/layout', () => ({
  Header: (props: { backLabel?: string }) => (
    <header data-testid="header">{props.backLabel}</header>
  ),
  Footer: () => <footer data-testid="footer" />,
}));

describe('About', () => {
  it('renders the page with title and narrative', () => {
    render(() => <About />);

    expect(screen.getByTestId('header')).toBeInTheDocument();
    expect(screen.getByTestId('footer')).toBeInTheDocument();
    expect(screen.getByText(/About/)).toBeInTheDocument();
    expect(screen.getByText(/LocalPulse is a personal project/)).toBeInTheDocument();
    expect(screen.getByAltText(/event posters on a community wall/i)).toBeInTheDocument();
  });

  it('shows author badge that opens creator card on click', () => {
    render(() => <About />);

    const badge = screen.getByRole('button', { name: /swadhin nanda/i });
    expect(badge).toBeInTheDocument();
    fireEvent.click(badge);
    expect(screen.getByText(/nanda\.swadhin@gmail\.com/)).toBeInTheDocument();
    expect(screen.getByText('github.com/bout3fiddy')).toBeInTheDocument();
    expect(screen.getByText('localpulse.nl')).toBeInTheDocument();
    expect(screen.getByText('fiddyresearch.com')).toBeInTheDocument();
  });

  it('shows back to events in header', () => {
    render(() => <About />);

    expect(screen.getByText('Back to events')).toBeInTheDocument();
  });
});
