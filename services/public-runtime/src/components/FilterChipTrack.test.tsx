import { render, screen, waitFor } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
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

  it('renders prefix label when prefixLabel is provided', () => {
    render(() => (
      <FilterChipTrack
        variant="event-filter"
        prefixLabel="10 events"
        items={[
          {
            key: 'all',
            label: 'All',
            active: true,
            onClick: vi.fn(),
          },
        ]}
      />
    ));

    const countLabel = screen.getByText('10 events');
    expect(countLabel).toBeInTheDocument();
    expect(countLabel).toHaveClass('filter-chip-track-count');
    expect(countLabel).toHaveAttribute('aria-live', 'polite');
  });

  it('does not render prefix label when prefixLabel is not provided', () => {
    render(() => (
      <FilterChipTrack
        variant="event-filter"
        items={[
          {
            key: 'all',
            label: 'All',
            active: true,
            onClick: vi.fn(),
          },
        ]}
      />
    ));

    expect(screen.queryByText(/events?$/)).toBeNull();
  });

  it('reveals the indicator without motion on first paint and animates later active changes', async () => {
    const rafCallbacks: FrameRequestCallback[] = [];
    const rafSpy = vi
      .spyOn(window, 'requestAnimationFrame')
      .mockImplementation((cb) => {
        rafCallbacks.push(cb);
        return rafCallbacks.length;
      });

    let setActiveTab!: (value: string) => void;

    render(() => {
      const [activeTab, setActiveTabSignal] = createSignal('all');
      setActiveTab = setActiveTabSignal;

      return (
        <FilterChipTrack
          variant="event-filter"
          showIndicator
          items={[
            {
              key: 'all',
              label: 'All',
              active: activeTab() === 'all',
              onClick: vi.fn(),
            },
            {
              key: 'weekend',
              label: 'Weekend',
              active: activeTab() === 'weekend',
              onClick: vi.fn(),
            },
          ]}
        />
      );
    });

    const allTab = screen.getByRole('button', { name: /all/i });
    const weekendTab = screen.getByRole('button', { name: /weekend/i });
    const indicator = document.querySelector('.event-filter-indicator') as HTMLElement;

    Object.defineProperty(allTab, 'offsetLeft', { value: 0, configurable: true });
    Object.defineProperty(allTab, 'offsetWidth', { value: 88, configurable: true });
    Object.defineProperty(weekendTab, 'offsetLeft', { value: 112, configurable: true });
    Object.defineProperty(weekendTab, 'offsetWidth', { value: 124, configurable: true });

    rafCallbacks.splice(0).forEach((cb) => cb(0));

    expect(indicator).toHaveClass('event-filter-indicator--ready');
    expect(indicator).not.toHaveClass('event-filter-indicator--animate');
    expect(indicator.style.transform).toBe('translateX(0px)');
    expect(indicator.style.width).toBe('88px');

    setActiveTab('weekend');
    const updatedWeekendTab = screen.getByRole('button', { name: /weekend/i });
    Object.defineProperty(updatedWeekendTab, 'offsetLeft', { value: 112, configurable: true });
    Object.defineProperty(updatedWeekendTab, 'offsetWidth', { value: 124, configurable: true });
    await waitFor(() => {
      rafCallbacks.splice(0).forEach((cb) => cb(0));
      expect(indicator).toHaveClass('event-filter-indicator--animate');
      expect(indicator.style.transform).toBe('translateX(112px)');
      expect(indicator.style.width).toBe('124px');
    });

    rafSpy.mockRestore();
  });
});
