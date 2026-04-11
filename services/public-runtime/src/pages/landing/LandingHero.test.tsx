import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it } from 'vitest';
import LandingHero from './LandingHero';

describe('LandingHero', () => {
  it('renders the hero title and subtitle', () => {
    render(() => <LandingHero />);

    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      /Discover your city's pulse/i,
    );
    expect(
      screen.getByText(/Sub-cultural events, workshops, communities and more/i),
    ).toBeInTheDocument();
  });
});
