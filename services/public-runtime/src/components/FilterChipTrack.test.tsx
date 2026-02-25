import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import FilterChipTrack from './FilterChipTrack';

describe('FilterChipTrack', () => {
  it('applies shared active classes for city-context variant', () => {
    render(() => (
      <FilterChipTrack
        variant="city-context"
        showIndicator
        items={[
          {
            key: 'all',
            label: 'All cities',
            active: true,
            href: '/cities',
          },
          {
            key: 'amsterdam',
            label: 'Amsterdam',
            active: false,
            href: '/cities/amsterdam',
          },
        ]}
      />
    ));

    const activeLink = screen.getByRole('link', { name: /all cities/i });
    expect(activeLink).toHaveClass('event-filter-tab--active');
    expect(activeLink).toHaveClass('city-context-chip--active');
    const track = activeLink.closest('.filter-chip-track');
    const indicatorState = track?.classList.contains('filter-chip-track--indicator-pending')
      || track?.classList.contains('filter-chip-track--indicator-ready');
    expect(indicatorState).toBe(true);
  });

  it('supports tab roles and aria-selected state', () => {
    const onClick = vi.fn();
    render(() => (
      <FilterChipTrack
        variant="event-filter"
        role="tablist"
        ariaLabel="Event filters"
        items={[
          {
            key: 'all',
            label: 'All',
            active: true,
            role: 'tab',
            ariaSelected: true,
            onClick,
          },
        ]}
      />
    ));

    expect(screen.getByRole('tablist', { name: /event filters/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /all/i })).toHaveAttribute(
      'aria-selected',
      'true'
    );
  });
});
