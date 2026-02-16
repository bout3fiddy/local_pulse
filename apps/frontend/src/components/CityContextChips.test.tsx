import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import CityContextChips from './CityContextChips';

describe('CityContextChips', () => {
  it('renders all-cities and city chips', () => {
    render(() => (
      <CityContextChips
        options={[
          { city: 'Amsterdam', slug: 'amsterdam', count: 4 },
          { city: 'Berlin', slug: 'berlin', count: 2 },
        ]}
        activeCitySlug={null}
        onSelectCity={() => undefined}
      />
    ));

    expect(screen.getByRole('link', { name: /All cities/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Amsterdam 4/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Berlin 2/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /All cities/i })).toHaveClass(
      'city-context-chip--active'
    );
    expect(
      screen.getByTestId('city-context-track').querySelector('.event-filter-indicator')
    ).toBeInTheDocument();
  });

  it('applies active state for the current city', () => {
    render(() => (
      <CityContextChips
        options={[{ city: 'Amsterdam', slug: 'amsterdam', count: 4 }]}
        activeCitySlug="amsterdam"
        onSelectCity={() => undefined}
      />
    ));

    expect(screen.getByRole('link', { name: /Amsterdam 4/i })).toHaveClass(
      'city-context-chip--active'
    );
  });

  it('calls onSelectCity when chips are clicked', () => {
    const onSelectCity = vi.fn();

    render(() => (
      <CityContextChips
        options={[{ city: 'Amsterdam', slug: 'amsterdam', count: 4 }]}
        activeCitySlug={null}
        onSelectCity={onSelectCity}
      />
    ));

    fireEvent.click(screen.getByRole('link', { name: /Amsterdam 4/i }));
    fireEvent.click(screen.getByRole('link', { name: /All cities/i }));

    expect(onSelectCity).toHaveBeenNthCalledWith(1, 'amsterdam');
    expect(onSelectCity).toHaveBeenNthCalledWith(2, null);
  });

  it('uses hero variant classes when rendered inside the hero', () => {
    render(() => (
      <CityContextChips
        options={[{ city: 'Amsterdam', slug: 'amsterdam', count: 4 }]}
        activeCitySlug={null}
        onSelectCity={() => undefined}
        inHero
      />
    ));

    expect(screen.getByLabelText(/browse by city/i)).toHaveClass('city-context-strip--hero');
  });
});
