import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import LandingHero from './LandingHero';

describe('LandingHero', () => {
  it('submits explore on enter and button click', () => {
    const onExplore = vi.fn();
    render(() => <LandingHero onExplore={onExplore} />);

    const input = screen.getByLabelText('Search events') as HTMLInputElement;
    fireEvent.input(input, { target: { value: 'techno' } });
    fireEvent.keyDown(input, { key: 'Enter' });

    expect(onExplore).toHaveBeenCalledWith('techno');

    fireEvent.click(screen.getByRole('button', { name: /explore/i }));
    expect(onExplore).toHaveBeenCalledTimes(2);
  });

  it('renders a search icon SVG inside the hero search pill', () => {
    const { container } = render(() => <LandingHero onExplore={vi.fn()} />);

    const iconWrapper = container.querySelector('.hero-search-icon');
    expect(iconWrapper).toBeInTheDocument();

    const svg = iconWrapper!.querySelector('svg');
    expect(svg).toBeInTheDocument();
    expect(svg!.getAttribute('viewBox')).toBe('0 0 24 24');
  });

  it('renders contextual chips below the search row when provided', () => {
    render(() => (
      <LandingHero
        onExplore={vi.fn()}
        cityContextChips={<div data-testid="hero-city-chips">City chips</div>}
      />
    ));

    expect(screen.getByTestId('hero-city-chips')).toBeInTheDocument();
  });
});
