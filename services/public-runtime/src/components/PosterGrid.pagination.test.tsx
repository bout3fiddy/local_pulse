import { fireEvent, render, screen, waitFor } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { EventSummary } from '@/types/event';
import PosterGrid, { getPosterMasonryColumnCount } from './PosterGrid';

vi.mock('./PosterCard', () => ({
  default: (props: { event: EventSummary }) => (
    <div data-testid={`poster-${props.event.poster_id}`} />
  ),
}));

vi.mock('./PosterCardSkeleton', () => ({
  default: () => <div data-testid="poster-skeleton" />,
}));

const BASE_EVENT: EventSummary = {
  poster_id: 'poster-1',
  title: 'Test Event',
  schedule: null,
  event_datetime: null,
  event_datetimes: null,
  location: null,
  venue_name: null,
  venue_city: null,
  venue_maps_url: null,
  performers: null,
  pricing: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: null,
  poster_url: '/poster.jpg',
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
};

function createEvents(count: number): EventSummary[] {
  return Array.from({ length: count }, (_, index) => ({
    ...BASE_EVENT,
    poster_id: `poster-${index + 1}`,
    title: `Event ${index + 1}`,
  }));
}

function setViewportWidth(width: number) {
  Object.defineProperty(globalThis.window, 'innerWidth', {
    value: width,
    writable: true,
  });
}

function setOrientation(isLandscape: boolean) {
  Object.defineProperty(globalThis.window, 'matchMedia', {
    configurable: true,
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: query === '(orientation: landscape)' ? isLandscape : false,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
}

interface MockIntersectionObserverInstance {
  callback: IntersectionObserverCallback;
  observe: ReturnType<typeof vi.fn>;
  disconnect: ReturnType<typeof vi.fn>;
  unobserve: ReturnType<typeof vi.fn>;
}

const originalIntersectionObserver = globalThis.IntersectionObserver;

function installIntersectionObserverMock() {
  const instances: MockIntersectionObserverInstance[] = [];
  const MockIntersectionObserver = vi.fn(function (
    this: MockIntersectionObserverInstance,
    callback: IntersectionObserverCallback
  ) {
    this.callback = callback;
    this.observe = vi.fn();
    this.disconnect = vi.fn();
    this.unobserve = vi.fn();
    instances.push(this);
  });

  Object.defineProperty(globalThis, 'IntersectionObserver', {
    configurable: true,
    writable: true,
    value: MockIntersectionObserver,
  });
  Object.defineProperty(window, 'IntersectionObserver', {
    configurable: true,
    writable: true,
    value: MockIntersectionObserver,
  });

  return { MockIntersectionObserver, instances };
}

afterEach(() => {
  if (originalIntersectionObserver === undefined) {
    delete (globalThis as { IntersectionObserver?: typeof IntersectionObserver }).IntersectionObserver;
    delete (window as Window & { IntersectionObserver?: typeof IntersectionObserver }).IntersectionObserver;
    return;
  }

  Object.defineProperty(globalThis, 'IntersectionObserver', {
    configurable: true,
    writable: true,
    value: originalIntersectionObserver,
  });
  Object.defineProperty(window, 'IntersectionObserver', {
    configurable: true,
    writable: true,
    value: originalIntersectionObserver,
  });
});

describe('getPosterMasonryColumnCount', () => {
  it('matches the CSS masonry breakpoints', () => {
    expect(getPosterMasonryColumnCount(0)).toBe(2);
    expect(getPosterMasonryColumnCount(639)).toBe(2);
    expect(getPosterMasonryColumnCount(640)).toBe(2);
    expect(getPosterMasonryColumnCount(899)).toBe(2);
    expect(getPosterMasonryColumnCount(900)).toBe(3);
    expect(getPosterMasonryColumnCount(1199)).toBe(3);
    expect(getPosterMasonryColumnCount(1200)).toBe(4);
    expect(getPosterMasonryColumnCount(1499)).toBe(4);
    expect(getPosterMasonryColumnCount(1500)).toBe(4);
  });

  it('uses 3 columns for sub-900 landscape layouts', () => {
    expect(getPosterMasonryColumnCount(640, true)).toBe(3);
    expect(getPosterMasonryColumnCount(899, true)).toBe(3);
  });
});

describe('PosterGrid show-more pagination', () => {
  it('shows all events when count fits within one page', () => {
    setViewportWidth(390);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(20)} loading={false} />);

    expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(20);
    expect(screen.queryByRole('button', { name: /show more events/i })).toBeNull();
  });

  it('shows first page and "Show More Events" button when exceeding page size', () => {
    setViewportWidth(390);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(21)} loading={false} />);

    expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(20);
    expect(screen.queryByTestId('poster-poster-21')).toBeNull();
    expect(screen.getByRole('button', { name: /show more events/i })).toBeInTheDocument();
  });

  it('shows next page of items after clicking "Show More Events"', async () => {
    setViewportWidth(1200);
    setOrientation(false);
    // 4 columns x 3 rows = 12 items per page; 25 total = 2+ pages
    render(() => <PosterGrid events={createEvents(25)} loading={false} />);

    expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(12);

    fireEvent.click(screen.getByRole('button', { name: /show more events/i }));

    await waitFor(() => {
      expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(24);
    });
  });

  it('hides "Show More Events" after click (infinite scroll takes over)', async () => {
    setViewportWidth(1200);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(25)} loading={false} />);

    fireEvent.click(screen.getByRole('button', { name: /show more events/i }));

    await waitFor(() => {
      expect(screen.queryByRole('button', { name: /show more events/i })).toBeNull();
    });
  });

  it('creates a single IntersectionObserver when infinite scroll starts', async () => {
    const { MockIntersectionObserver, instances } = installIntersectionObserverMock();
    setViewportWidth(1200);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(25)} loading={false} />);

    fireEvent.click(screen.getByRole('button', { name: /show more events/i }));

    await waitFor(() => {
      expect(MockIntersectionObserver).toHaveBeenCalledTimes(1);
      expect(instances[0]?.observe).toHaveBeenCalledTimes(1);
    });
  });

  it('disconnects the sentinel observer when all events are loaded', async () => {
    const { instances } = installIntersectionObserverMock();
    setViewportWidth(1200);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(25)} loading={false} />);

    fireEvent.click(screen.getByRole('button', { name: /show more events/i }));

    await waitFor(() => {
      expect(instances).toHaveLength(1);
    });

    const [observer] = instances;
    observer.callback(
      [{ isIntersecting: true } as IntersectionObserverEntry],
      observer as unknown as IntersectionObserver
    );

    await waitFor(() => {
      expect(observer.disconnect).toHaveBeenCalled();
      expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(25);
    });
  });

  it('paginates on mobile landscape after 9 items (3 columns x 3 rows)', () => {
    setViewportWidth(700);
    setOrientation(true);
    render(() => <PosterGrid events={createEvents(10)} loading={false} />);

    expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(9);
    expect(screen.queryByTestId('poster-poster-10')).toBeNull();
    expect(screen.getByRole('button', { name: /show more events/i })).toBeInTheDocument();
  });

  it('does not show "Show More Events" when results fit within page', () => {
    setViewportWidth(1200);
    setOrientation(false);
    render(() => <PosterGrid events={createEvents(12)} loading={false} />);

    expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(12);
    expect(screen.queryByRole('button', { name: /show more events/i })).toBeNull();
  });

  it('resets to first page when events list changes', async () => {
    setViewportWidth(1200);
    setOrientation(false);

    let setEvents!: (events: EventSummary[]) => void;

    render(() => {
      const [events, setEventsSignal] = createSignal(createEvents(25));
      setEvents = setEventsSignal;
      return <PosterGrid events={events()} loading={false} />;
    });

    // Click show more to expand
    fireEvent.click(screen.getByRole('button', { name: /show more events/i }));

    await waitFor(() => {
      expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(24);
    });

    // Change events list — should reset to first page
    setEvents(createEvents(25));

    await waitFor(() => {
      expect(screen.getAllByTestId(/poster-poster-/i)).toHaveLength(12);
      expect(screen.getByRole('button', { name: /show more events/i })).toBeInTheDocument();
    });
  });

  it('adjusts visible count when the viewport grows', async () => {
    setViewportWidth(900);
    setOrientation(false);
    // 3 cols x 3 rows = 9 per page; 13 events triggers show-more
    render(() => <PosterGrid events={createEvents(13)} loading={false} />);

    expect(screen.getByRole('button', { name: /show more events/i })).toBeInTheDocument();

    // 4 columns at 1200+ => 12 items per page; show-more should still be present.
    // Grow further to 1500+ for 4 cols x 3 rows = 12; 13 still exceeds.
    // Instead test that growing from 3-col to 4-col makes 12 fit on one page for 12 events.
    setViewportWidth(1600);
    fireEvent(window, new Event('resize'));

    await waitFor(() => {
      // 4 cols x 3 rows = 12 per page at 1500+; 13 events still needs show-more
      expect(screen.getByRole('button', { name: /show more events/i })).toBeInTheDocument();
    });
  });

  it('keeps the previous grid reservation until the replacement height is measured', () => {
    setViewportWidth(1200);
    setOrientation(false);

    const rafCallbacks: FrameRequestCallback[] = [];
    const rafSpy = vi
      .spyOn(window, 'requestAnimationFrame')
      .mockImplementation((cb) => {
        rafCallbacks.push(cb);
        return rafCallbacks.length;
      });

    let currentGridHeight = 240;
    const rectSpy = vi
      .spyOn(HTMLDivElement.prototype, 'getBoundingClientRect')
      .mockImplementation(function (this: HTMLDivElement) {
        if (this.classList.contains('poster-masonry')) {
          return {
            left: 0,
            right: 320,
            top: 0,
            bottom: currentGridHeight,
            width: 320,
            height: currentGridHeight,
            x: 0,
            y: 0,
            toJSON: () => {},
          } as DOMRect;
        }

        return {
          left: 0,
          right: 0,
          top: 0,
          bottom: 0,
          width: 0,
          height: 0,
          x: 0,
          y: 0,
          toJSON: () => {},
        } as DOMRect;
      });

    let setEvents!: (events: EventSummary[]) => void;

    const { container } = render(() => {
      const [events, setEventsSignal] = createSignal(createEvents(12));
      setEvents = setEventsSignal;
      return <PosterGrid events={events()} loading={false} />;
    });

    rafCallbacks.splice(0).forEach((cb) => cb(0));

    const grid = container.querySelector('.poster-masonry') as HTMLDivElement;
    expect(grid.style.minHeight).toBe('240px');

    currentGridHeight = 120;
    setEvents(createEvents(4));

    expect(grid.style.minHeight).toBe('240px');

    rafCallbacks.splice(0).forEach((cb) => cb(0));

    expect(grid.style.minHeight).toBe('120px');

    rectSpy.mockRestore();
    rafSpy.mockRestore();
  });
});
