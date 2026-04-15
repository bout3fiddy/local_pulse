import { render, screen } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import FilterChipTrack from './FilterChipTrack';
import { buildDropletKeyframes } from './useSlidingIndicator';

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

  it('suppresses active class on the target while the droplet is animating', async () => {
    const rafCallbacks: FrameRequestCallback[] = [];
    const rafSpy = vi
      .spyOn(window, 'requestAnimationFrame')
      .mockImplementation((cb) => {
        rafCallbacks.push(cb);
        return rafCallbacks.length;
      });

    type MockAnimation = {
      onfinish: (() => void) | null;
      cancel: () => void;
      playbackRate: number;
    };
    let latestAnimation: MockAnimation | null = null;
    const animateSpy = vi.fn(() => {
      latestAnimation = { onfinish: null, cancel: vi.fn(), playbackRate: 1 };
      return latestAnimation;
    });
    const protoAnimate = HTMLElement.prototype as unknown as { animate?: unknown };
    const hadAnimate = 'animate' in protoAnimate;
    const originalAnimate = protoAnimate.animate;
    protoAnimate.animate = animateSpy;

    try {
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

      Object.defineProperty(allTab, 'offsetLeft', { value: 0, configurable: true });
      Object.defineProperty(allTab, 'offsetWidth', { value: 88, configurable: true });
      Object.defineProperty(weekendTab, 'offsetLeft', { value: 112, configurable: true });
      Object.defineProperty(weekendTab, 'offsetWidth', { value: 124, configurable: true });

      rafCallbacks.splice(0).forEach((cb) => cb(0));

      expect(allTab).toHaveClass('event-filter-tab--active');

      setActiveTab('weekend');
      const animatingWeekend = screen.getByRole('button', { name: /weekend/i });
      const animatingAll = screen.getByRole('button', { name: /all/i });

      expect(animateSpy).toHaveBeenCalled();
      expect(latestAnimation).not.toBeNull();

      // Regression guard: while the droplet is mid-flight, no pill owns
      // `--active`, otherwise the target flashes transparent/white before the
      // orange indicator arrives.
      expect(animatingWeekend).not.toHaveClass('event-filter-tab--active');
      expect(animatingAll).not.toHaveClass('event-filter-tab--active');
      expect(animatingAll).toHaveClass('event-filter-tab--covered');

      latestAnimation!.onfinish?.();
      rafCallbacks.splice(0).forEach((cb) => cb(0));

      const finishedWeekend = screen.getByRole('button', { name: /weekend/i });
      const finishedAll = screen.getByRole('button', { name: /all/i });
      expect(finishedWeekend).toHaveClass('event-filter-tab--active');
      expect(finishedAll).not.toHaveClass('event-filter-tab--active');
      expect(finishedAll).not.toHaveClass('event-filter-tab--covered');
    } finally {
      if (hadAnimate) {
        protoAnimate.animate = originalAnimate;
      } else {
        delete protoAnimate.animate;
      }
      rafSpy.mockRestore();
    }
  });

  it('reveals the indicator on first paint and snaps position on active change', async () => {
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

    // Flush rAF to trigger initial measurement
    rafCallbacks.splice(0).forEach((cb) => cb(0));

    expect(indicator).toHaveClass('event-filter-indicator--ready');
    expect(indicator.style.transform).toBe('translateX(0px)');
    expect(indicator.style.width).toBe('88px');

    // Change active tab — in JSDOM, WAAPI is unavailable so the hook
    // falls back to instant snap via updateIndicator()
    setActiveTab('weekend');
    const updatedWeekendTab = screen.getByRole('button', { name: /weekend/i });
    Object.defineProperty(updatedWeekendTab, 'offsetLeft', { value: 112, configurable: true });
    Object.defineProperty(updatedWeekendTab, 'offsetWidth', { value: 124, configurable: true });
    await vi.waitFor(() => {
      rafCallbacks.splice(0).forEach((cb) => cb(0));
      expect(indicator.style.transform).toBe('translateX(112px)');
      expect(indicator.style.width).toBe('124px');
    });

    rafSpy.mockRestore();
  });
});

describe('buildDropletKeyframes', () => {
  const geometries = [
    { left: 0, width: 80 },
    { left: 88, width: 100 },
    { left: 196, width: 120 },
    { left: 324, width: 90 },
  ];

  it('returns empty array when fromIdx equals toIdx', () => {
    expect(buildDropletKeyframes(0, 0, geometries)).toEqual([]);
  });

  it('builds correct keyframes for a single hop forward', () => {
    const kf = buildDropletKeyframes(0, 1, geometries);

    // Start (on button 0), expand (covers 0+1), end (on button 1)
    expect(kf).toHaveLength(3);

    expect(kf[0].offset).toBe(0);
    expect(kf[0].transform).toBe('translateX(0px)');
    expect(kf[0].width).toBe('80px');

    // Expand: covers btn0.left to btn1.right
    expect(kf[1].transform).toBe('translateX(0px)');
    expect(kf[1].width).toBe('188px'); // 88 + 100

    // End: settled on button 1
    expect(kf[2].offset).toBe(1);
    expect(kf[2].transform).toBe('translateX(88px)');
    expect(kf[2].width).toBe('100px');
  });

  it('builds correct keyframes for multi-hop forward', () => {
    const kf = buildDropletKeyframes(0, 3, geometries);

    // 3 hops: start + (expand + contract) * 2 + expand + end = 3 + 2*2 = 7
    // Actually: start(1) + hop0: expand(1) + contract(1) + hop1: expand(1) + contract(1) + hop2: expand(1) + end(1) = 7
    expect(kf).toHaveLength(7);

    // Start on button 0
    expect(kf[0].transform).toBe('translateX(0px)');

    // End on button 3
    expect(kf[kf.length - 1].offset).toBe(1);
    expect(kf[kf.length - 1].transform).toBe('translateX(324px)');
    expect(kf[kf.length - 1].width).toBe('90px');
  });

  it('builds correct keyframes for backward hop', () => {
    const kf = buildDropletKeyframes(2, 0, geometries);

    expect(kf).toHaveLength(5); // 2 hops: start + expand + contract + expand + end

    // Start on button 2
    expect(kf[0].transform).toBe('translateX(196px)');
    expect(kf[0].width).toBe('120px');

    // End on button 0
    expect(kf[kf.length - 1].transform).toBe('translateX(0px)');
    expect(kf[kf.length - 1].width).toBe('80px');
  });

  it('all offsets are monotonically increasing between 0 and 1', () => {
    const kf = buildDropletKeyframes(0, 3, geometries);
    for (let i = 1; i < kf.length; i++) {
      expect(kf[i].offset).toBeGreaterThan(kf[i - 1]!.offset as number);
    }
    expect(kf[0].offset).toBe(0);
    expect(kf[kf.length - 1].offset).toBe(1);
  });
});
